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

// The tools: what each does, when it runs and what came of it; setting one up inside the desk; adding another.

async function start(tool, action) {
  if (action.effect === 'changes' && !await ask(t('confirm_changes', { action: action.label, changes: tool.changes || tool.about }), t('start'))) return false;
  if (action.effect === 'deletes' && !await ask(t('confirm_deletes', { name: tool.id }), t('start'), tool.id, true)) return false;
  await post('run', { id: tool.id, action: action.id, confirm: action.effect === 'deletes' ? tool.id : true });
  return true;
}
const busy = tool => ['running', 'starting', 'waiting'].includes(tool.state);
const stop = async tool => { if (tool.stop_warning && !tool.installing && !await ask(tool.stop_warning, t('stop'))) return; await post('stop', { id: tool.id }); };

function field(label, given, help) {
  const { options, class: more = '', ...rest } = given, looks = { ...rest, class: 'inp ' + more };
  const input = options ? h('select', looks, options.map(([value, text]) => h('option', { value, selected: value === given.value }, text))) : rest.rows ? h('textarea', looks) : h('input', looks);
  return h('label', {}, h('b', {}, label), help && h('span', { class: 'help' }, help), options ? opens(input) : input);
}
const tick = (label, given, help) => h('label', { class: 'sw' }, h('span', {}, h('b', {}, label), help && h('span', { class: 'help' }, help)), h('input', { type: 'checkbox', role: 'switch', ...given }));
const copy = (text, label) => h('div', { class: 'copy' }, label && h('div', { class: 'sm dim' }, label), h('pre', { class: 'log' }, text), h('div', { class: 'row' }, button(t('copy'), async () => {
  const box = h('textarea', { class: 'ltr', readonly: true, value: text });   // the clipboard of the browser is closed to a page without https
  if (navigator.clipboard) await navigator.clipboard.writeText(text);
  else { document.body.append(box); box.select(); document.execCommand('copy'); box.remove(); }
  tell(t('copied'));
}, { class: 'btn small' })));
/** What is open and shut again below its line. */
const folded = (title, open, ...inside) => h('details', { class: 'fold', open }, h('summary', {}, title), inside);

/** Somebody else's program is set up only by who knows the password, not by who happens to sit in front of the page. */
function sworn(text, yes) {
  return new Promise(done => {
    const word = h('input', { type: 'password', class: 'inp', autocomplete: 'current-password', required: true, 'aria-label': t('password') });
    const box = h('dialog', {}, h('form', { method: 'dialog', onsubmit: e => { e.preventDefault(); box.close('yes'); } }, h('p', {}, text), h('label', {}, h('b', {}, t('password')), word), h('div', { class: 'row' }, h('button', { class: 'btn go' }, yes), h('button', { type: 'button', class: 'btn quiet', onclick: () => box.close('') }, t('cancel')))));
    box.addEventListener('close', () => { box.remove(); done(box.returnValue === 'yes' ? word.value : ''); });
    document.body.append(box);
    box.showModal();
  });
}

const badge = tool => h('span', { class: 'mark', 'aria-hidden': 'true' }, tool.name[0].toUpperCase());
const TOOL_SIGNS = { live: 'runs', good: 'ok', warn: 'ask', bad: 'no' };
const toolSign = (state, more) => sign(TOOL_SIGNS[TONE[state]] || (state === 'warnings' ? 'odd' : ['off', 'not_connected', 'not_installed'].includes(state) ? 'off' : 'wait'), more);

/** One line about a tool, with its sign: what it does now, or how it ended last and when that was. */
function lately(tool) {
  if (tool.installing) return [toolSign('running'), h('span', {}, t('installing', { step: tool.installing.step }))];
  if (!tool.on && tool.state === 'off') return [toolSign('off'), h('span', {}, t('not_used'))];
  if (tool.since) return [toolSign('running'), h('span', {}, sentence('running_since', { time: clock(tool.since) }))];
  if (['setup', 'waiting', 'not_connected', 'not_installed', 'unreadable', 'unread', 'look', 'down', 'up', 'unknown'].includes(tool.state) || !tool.last) return [toolSign(tool.state), h('span', {}, of('states', tool.state))];
  return [toolSign(tool.last.state), h('span', {}, of('states', tool.last.state), h('small', {}, moment(tool.last.started || tool.last.asked)))];
}

const canInstall = tool => tool.project && !tool.inside && !(tool.on && !['not_connected', 'not_installed', 'off'].includes(tool.state));

async function toolsPage(mine) {
  let before = '';
  const row = tool => h('li', { class: 'entry', 'data-row': tool.id }, badge(tool), h('div', {}, h('h3', {}, h('a', { href: '#/tool/' + tool.id }, bdi(tool.name)), h('small', {}, tool.project ? latin(tool.project) : of('kinds', tool.kind))), h('p', { class: 'sm dim' }, bdi(tool.about))),
    h('div', { class: 'nums' }, tool.next && h('span', { class: 'told' }, h('span', {}, t('tools_next')), ' ', next(tool.next))), h('div', { class: 'stands' }, lately(tool)),
    h('div', { class: 'goes' }, canInstall(tool) && !tool.installing && !busy(tool) ? h('a', { class: 'btn small', href: '#/tool/' + tool.id, 'aria-label': `${t('install')}${colon()}${tool.name}` }, t('install')) : icon('fwd')));
  const draw = async () => {
    const data = await get('home'), same = JSON.stringify({ ...data, now: 0, clock: 0 });
    if (mine !== turn || same === before) return;
    const waiting = data.tools.filter(canInstall), used = data.tools.filter(x => x.on && !waiting.includes(x)), rest = data.tools.filter(x => !x.on && !waiting.includes(x));
    const address = h('input', { class: 'inp ltr', name: 'address', placeholder: 'https://github.com/…', 'aria-label': t('address_github'), inputmode: 'url', required: true });
    if (page.querySelector('.addgit input:focus')) return;   // somebody is writing
    before = same;
    const group = (title, rows) => rows.length > 0 && h('section', { class: 'sec' }, h('header', {}, h('h2', {}, title)), h('ul', { class: 'ledger' }, rows.map(row)));
    put(mine, h('div', { class: 'wrap' }, heading(t('tools'), t('tools_text')), used.length > 0 && h('ul', { class: 'ledger' }, used.map(row)), group(t('ready_to_install'), waiting),
      h('section', { class: 'sec' }, h('header', {}, h('h2', {}, t('add_git'))), h('p', { class: 'sm dim' }, t('add_git_text')), h('form', { class: 'addgit', onsubmit: e => { e.preventDefault(); go('#/add/' + encodeURIComponent(address.value.trim())); } }, address, h('button', { class: 'btn' }, t('read')))),
      group(t('not_used'), rest)));
  };
  await draw();
  every(5, mine, draw);
}

// ---- one tool

async function toolPage(mine, id) {
  let tool = await get('tool', { id });
  const top = h('div'), output = h('pre', { class: 'log', tabindex: '0' }), log = h('section', { class: 'sec' }, h('header', {}, h('h2', {}, t('output'))), output), runs = h('section', { class: 'sec' }), result = h('section', { class: 'result' });
  // The page is made for one state. In another one it is made anew, but not while somebody is filling something in or is being asked.
  const shape = () => [tool.connected, tool.on, !!tool.fell, tool.kind, tool.inside?.version, tool.inside?.at, !!tool.installing].join(), made = shape();
  let drawn = '';
  const again = async () => {
    tool = await get('tool', { id });
    if (mine !== turn) return;
    if (shape() !== made && !document.querySelector('dialog[open], #page form.changed, #page form input:not([type=checkbox]):focus')) { show(true); return; }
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
    swap(top, h('div', { class: 'head' }, badge(tool), h('div', {}, h('h1', {}, bdi(tool.name)), h('p', {}, bdi(tool.about))), h('div', { class: 'row end' }, busy(tool) && !(tool.state === 'running' && !tool.connected && !tool.installing) ? button([icon('stop'), t('stop')], async () => { await stop(tool); await again(); })
      : runnable && tool.actions.filter(a => a.offered).map((a, i) => button([!i && icon('play'), a.label], async () => { if (await start(tool, a)) await again(); }, { class: i ? 'btn' : 'btn go' })), tool.page && h('a', { class: 'btn', href: tool.page, target: '_blank', rel: 'noopener noreferrer' }, icon('open'), t('open_page')),
      !tool.on && !canInstall(tool) && button(t('turn_on'), async () => { await post('configure', { id, on: true }); await again(); }, { class: 'btn go' }))));
    const step = tool.installing?.step, failed = last?.state === 'failed', facts = failed ? last.facts : tool.facts;
    swap(result, h('h2', {}, tool.installing ? t('installing_title', { name: tool.name }) : tool.since ? sentence('running_since', { time: clock(tool.since) }) : last ? [t('last'), colon(), moment(last.started || last.asked), last.started && last.ended ? [t('comma'), length(last.ended - last.started)] : ''] : t('never_ran')),
      !tool.installing && h('div', { class: 'standing' }, toolSign(tool.state), h('p', {}, h('b', {}, of('states', tool.state)), (last?.why || tool.waits_for || tool.slow) && t('full_stop'), last?.why ? [gap(), of('why', last.why)] : '', tool.waits_for && [gap(), sentence('waits_for', { name: tool.waits_for })], tool.slow && [gap(), t('takes_long')])),
      tool.installing && h('ol', { class: 'steps' }, [1, 2, 3, 4].map(n => h('li', { class: n > step ? 'later' : '', 'aria-current': n === step && 'step' }, sign(n < step ? 'ok' : n === step ? 'runs' : 'wait'), h('span', {}, t('install_step_' + n)), h('span', { class: 'xs faint name', dir: 'ltr' }, n === step ? tool.installing.line.replace(/^step \d of 4: /, '') : '')))),
      !tool.installing && facts.length > 0 && h('dl', { class: 'tallies' }, facts.map(f => h('div', {}, h('dt', {}, f.label), h('dd', { class: typeof f.value === 'number' || String(f.value).length < 9 ? '' : 'long' }, bdi(number(f.value)))))),
      !tool.installing && tool.open > 0 && fixPlace() && h('p', { class: 'row' }, h('a', { class: 'btn small', href: fixPlace() }, icon('fix'), t('open_count', { count: number(tool.open) }))));
    runs.hidden = tool.runs.length < 2;
    swap(runs, h('header', {}, h('h2', {}, t('history'))), h('ul', { class: 'past' }, tool.runs.map(r => h('li', {}, toolSign(r.state, 'small'), h('div', {}, h('b', {}, of('states', r.state)), h('span', { class: 'dim' }, moment(r.started || r.asked)), r.why && h('p', { class: 'xs dim' }, of('why', r.why), r.exit ? ` (${r.exit})` : '')),
      h('span', { class: 'xs faint' }, r.action === 'install' ? [t('install_run'), t('comma')] : tool.actions.length > 1 && [bdi(tool.actions.find(a => a.id === r.action)?.label || r.action), t('comma')], of('by', r.by)), h('span', { class: 'sm n' }, r.started && r.ended ? length(r.ended - r.started) : '')))));
  };
  const form = (title, parts, save, given = {}) => {
    const said = h('p', { class: 'answer', role: 'status' }), touched = () => box.classList.add('changed');
    const box = h('form', { class: 'form', oninput: touched, onchange: touched, onsubmit: doing(async () => { await save(box.elements); box.classList.remove('changed'); said.className = 'answer good'; said.textContent = t('saved'); await again(); }, said) }, parts, h('div', { class: 'row' }, h('button', { class: 'btn' }, t('save'))), said);
    return h('section', { class: 'part', ...given }, title && h('h2', {}, title), box);
  };
  const planned = tool.actions.filter(a => a.effect !== 'deletes'), plan = tool.schedule, here = clock(Date.now() / 1000), late = Math.abs(minutesOf(here) - minutesOf(tool.clock)), lives = tool.on && !tool.installing;
  const main = [result, tool.fell && h('section', { class: 'sec fell' }, h('header', {}, h('h2', {}, sign('ask'), t('fell_title'))), h('p', { class: 'dim' }, t('fell_text')), h('ul', { class: 'plain' }, tool.fell.map(f => h('li', {}, t('fell_row', { label: f.label, was: number(f.was), now: number(f.now) })))),
      h('div', { class: 'row' }, button(t('take'), async () => { await post('held', { tool: id, accept: true }); await again(); }), button(t('drop'), async () => { await post('held', { tool: id, accept: false }); await again(); }))),
    tool.project && !tool.inside && !tool.installing && installPart(tool, again), log, runs,
    tool.files && folded(t('files_title'), false, h('p', {}, t('files_text')), copy(tool.files.map(f => '      - url: ' + f).join('\n')), h('p', { class: 'dim sm' }, t('files_note'))),
    tool.ignore && folded(t('import_title'), false, h('p', {}, t('import_text')), h('label', { class: 'from' }, h('span', { class: 'btn small' }, t('import_choose')), h('input', { type: 'file', class: 'vh', accept: '.json,application/json', onchange: async e => {
      try { tell(many('imported', (await post('import', { tool: id, table: JSON.parse(await e.target.files[0].text()) })).count)); } catch (error) { tell(error instanceof Wrong ? error.message : of('errors', 'not_a_list')); }
      e.target.value = '';
    } }))),
    tool.compose && folded(t(tool.connected ? 'connected_title' : 'connect_title'), tool.on && !tool.connected && !tool.project, h('p', {}, t('connect_text')), h('ol', {}, [1, 2, 3].map(n => h('li', {}, t('connect_' + n)))), !tool.on && h('div', { class: 'row' }, button(t('turn_on'), async () => { await post('configure', { id, on: true }); await again(); })),
      h('div', { class: 'row' }, h('a', { class: 'btn small', href: '/runner.sh', download: 'runner.sh' }, t('download'))), copy(tool.compose, t('lines')), h('p', { class: 'dim sm' }, t('connect_note')), button(t('new_token'), async () => { if (await ask(t('new_token_ask'), t('new_token'), '', true)) { await post('token', { id }); show(); } }, { class: 'btn small quiet' })),
    tool.watch && folded(t('log_title'), !!tool.log, form('', [h('p', { class: 'dim' }, t('log_text')), field(t('log_path'), { name: 'log', value: tool.log, class: 'ltr', placeholder: '/volume1/docker/kometa/config/logs/meta.log' })], async f => { if (!tool.on) await post('configure', { id, on: true }); await post('configure', { id, log: f.log.value }); })),
    tool.published && folded(t('published_title'), false, h('p', {}, t('published_text')), copy(tool.published))];
  const beside = [lives && tool.settings.length > 0 && form(t('tool_settings'), tool.settings.map(s => s.type === 'switch' ? tick(s.label, { name: s.key, checked: s.value === 'true' }, s.help)
      : field(s.label, { name: s.key, value: s.value, ...(s.type === 'choice' ? { options: s.choices.map(c => [c, c]) } : s.type === 'secret' ? { type: 'password', class: 'ltr', autocomplete: 'off', placeholder: s.set ? '••••••••' : '' } : { type: s.type === 'number' ? 'number' : 'text', min: s.min, max: s.max, dir: 'auto' }) }, [s.help, s.set ? gap() + t('secret_set') : ''])),
      f => post('configure', { id, values: Object.fromEntries(tool.settings.map(s => [s.key, s.type === 'switch' ? f[s.key].checked : f[s.key].value])) })),
    lives && planned.length > 0 && form(t('schedule'), [tick(t('schedule_on'), { name: 'on', checked: plan.on }, late > 5 && late < 1435 ? t('clock_differs', { time: tool.clock, here }) : ''), planned.length > 1 && field(t('what'), { name: 'action', value: plan.action, options: planned.map(a => [a.id, a.label]) }), field(t('time'), { type: 'time', name: 'time', value: plan.time, required: true, class: 'n' }),
      h('fieldset', {}, h('legend', {}, t('days')), h('div', { class: 'days7' }, weekFrom().map(i => (i + 6) % 7).map(d => h('label', {}, h('input', { type: 'checkbox', name: 'day' + d, checked: plan.days.includes(d) }), h('span', {}, of('weekdays', d))))))],
      f => post('configure', { id, schedule: { on: f.on.checked, action: planned.length > 1 ? f.action.value : planned[0].id, time: f.time.value, days: [0, 1, 2, 3, 4, 5, 6].filter(d => f['day' + d].checked) } })),
    tool.inside && !tool.installing && insidePart(tool, again),
    h('div', { class: 'part ends' }, tool.home && h('p', { class: 'sm' }, h('a', { class: 'link', href: tool.home, target: '_blank', rel: 'noopener noreferrer', title: t('opens_new') }, t('project'))), tool.written_for && h('p', { class: 'sm dim' }, t('written_for', { version: tool.written_for })), h('div', { class: 'row' }, tool.on && tool.kind !== 'program' && button(t('stop_using'), async () => { await post('configure', { id, on: false }); await again(); }, { class: 'btn small quiet' }),
      !tool.shipped && button(t('remove'), async () => { if (await ask(t('remove_ask', { name: tool.name }), t('remove'), '', true)) { await post('remove', { id }); go('#/tools'); } }, { class: 'btn small quiet bad' })))];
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
  return h('section', { class: 'offer' }, h('h2', {}, t('install_title')), h('p', {}, t('install_text')), h('dl', { class: 'facts' }, [[t('install_from'), latin(tool.recipe.repository + (tool.recipe.version ? ' ' + tool.recipe.version : ''))], tool.recipe.uses.length && [t('install_reads'), latin(tool.recipe.uses.map(s => s[0].toUpperCase() + s.slice(1)).join(t('list_comma')))], tool.recipe.changes && [t('tool_changes'), tool.recipe.changes]].filter(Boolean).map(([a, b]) => h('div', {}, h('dt', {}, a), h('dd', {}, b)))),
    tool.on && tool.connected && h('p', { class: 'has' }, sign('ask'), h('span', {}, t('install_twice'))), h('div', { class: 'row' }, button(t('install'), async () => { if (await install(tool)) await again(); }, { class: 'btn go' })), needs.length ? h('p', { class: 'sm dim' }, t('install_needs', { name: needs.map(s => s[0].toUpperCase() + s.slice(1)).join(t('list_comma')) })) : '');
}
function insidePart(tool, again) {
  const i = tool.inside;
  return h('section', { class: 'part' }, h('h2', {}, t('inside_title')), h('p', { class: 'sm dim' }, latin(i.version), t('comma'), size(i.size), t('comma'), moment(i.at)), !i.fits && h('p', { class: 'has' }, sign('ask'), h('span', {}, t('install_again'))), h('div', { class: 'row' }, !i.fits && button(t('install'), async () => { if (await install(tool)) await again(); }, { class: 'btn small go' }), button(t('update'), async () => { if (await install(tool, true)) await again(); }, { class: 'btn small' }),
    i.before && button(t('give_back', { version: i.before }), async () => { await post('give-back', { id: tool.id }); show(true); }, { class: 'btn small' }), button(t('uninstall'), async () => {
      const all = h('input', { type: 'checkbox' });
      if (!await ask([t('uninstall_ask', { name: tool.name }), h('label', { class: 'check' }, all, h('span', {}, t('uninstall_all')))], t('uninstall'), '', true)) return;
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
  }, said) }, address, h('div', { class: 'row' }, h('button', { class: 'btn go' }, t('read')), button(t('by_hand'), async () => { asked++; rest.replaceChildren(handForm('', {}, '')); })));
  put(mine, h('div', { class: 'wrap' }, h('a', { class: 'btn quiet small up show', href: '#/tools' }, icon('back'), t('tools')), heading(t('add'), t('add_intro')), form, h('p', { class: 'sm dim' }, t('add_git_text')), said, rest));
  if (given) form.requestSubmit();
}

async function added(id, name, description) {
  await post('add', { id, description });
  tell(t('added', { name }));
  go('#/tool/' + id);
}

const will = actions => h('div', {}, h('h3', {}, t('will_run')), h('ul', { class: 'plain will' }, actions.map(a => h('li', {}, h('div', {}, h('b', {}, a.label), h('code', { class: 'ltr' }, Array.isArray(a.command) ? a.command.join(' ').replace('{python}', 'python') : a.command)), h('span', { class: 'sm has' }, sign(a.effect === 'deletes' ? 'no' : a.effect === 'changes' ? 'odd' : 'ok', 'small'), of('effects', a.effect))))), h('p', { class: 'dim sm' }, t('said_by_author')));

function readyForm(found) {
  const d = found.description, said = h('p', { class: 'answer', role: 'alert' }), id = h('input', { class: 'inp ltr', value: found.id, required: true }), actions = d.install ? d.install.actions : d.actions;
  return h('section', { class: 'sec narrow' }, h('header', {}, h('h2', {}, bdi(d.name))), h('p', {}, d.about), d.changes && h('p', {}, h('b', {}, t('tool_changes') + colon()), d.changes), h('p', {}, t('ready_text')), actions.length > 0 && will(actions),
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
  }, said) }, h('label', {}, h('b', {}, t('kind')), opens(kind)), help, parts, said, h('div', { class: 'row' }, h('button', { class: 'btn go' }, t('add_it'))));
  fit();
  return h('section', { class: 'sec narrow' }, intro && h('p', { class: 'dim' }, intro), form);
}

// ---- settings

/** The sections of the library, each with what is in it and its switch. A switch works at once, and the names of the pages follow it. */
function sectionsSetting(data) {
  const shelves = h('fieldset', { class: 'shelves' }), plex = { videos: [], ...data.servers.plex };
  const chosen = async given => {
    const now = await post('settings', given);
    Object.assign(about, { sections: now.sections, art: now.art });
    sectionsAnew();
    frame('settings');
    return now;
  };
  let turns = Promise.resolve();
  /** One switch after the other, each as it stands when it is its turn. One that could not be done is put back. */
  const trying = (box, what) => { turns = turns.catch(() => {}).then(async () => { try { await what(); } catch (error) { if (!(error instanceof Wrong)) throw error; box.checked = !box.checked; tell(error.message); } }); };
  /** The libraries of Plex that other videos are read from. They are asked for only when somebody wants the section. */
  const offer = async () => {
    shelves.hidden = !about.sections.other;
    if (shelves.hidden) return;
    if (!plex.url) { swap(shelves, h('p', { class: 'help' }, t('videos_connect'), gap(), h('a', { class: 'link', href: '#/app/plex' }, t('connect_it')))); return; }
    swap(shelves, h('p', { class: 'help', role: 'status' }, t('loading')));
    let found;
    try { found = (await get('plex-libraries')).libraries; } catch (error) { if (!(error instanceof Wrong)) throw error; }
    const rows = (found || []).filter(l => l.kind === 'video' || plex.videos.includes(l.id));
    swap(shelves, !found ? h('p', { class: 'help' }, t('videos_unread')) : !rows.length ? h('p', { class: 'help' }, t('videos_none')) : [h('legend', {}, t('videos_from')), rows.map(l => h('label', { class: 'check' }, h('input', { type: 'checkbox', value: l.id, checked: plex.videos.includes(l.id), onchange: e => trying(e.target, async () => {
      const boxes = [...shelves.querySelectorAll('input')], videos = [...plex.videos.filter(v => !boxes.some(b => b.value === v)), ...boxes.filter(b => b.checked).map(b => b.value)];   // all of them, since another one may have been ticked meanwhile
      plex.videos = (await chosen({ plex: { url: plex.url, page: plex.page, key: '', videos } })).servers.plex.videos;
    }) }), h('span', { dir: 'auto' }, l.name)))]);
  };
  const row = name => {
    const [, mark, server] = SECTIONS[name], holds = data.holds?.[name], joined = data.servers[server]?.url;
    return h('li', {}, icon(mark), h('label', { class: 'sw' }, h('span', {}, h('b', {}, of('sections', name)), h('span', { class: 'help' }, of('section_from', name)), h('span', { class: 'help holds' }, holds ? [many(COUNTED[name], holds.count), t('comma'), size(holds.size)] : !joined && t('not_connected_yet', { name: titled(server) }))),
      h('input', { type: 'checkbox', role: 'switch', checked: data.sections[name], 'aria-label': of('sections', name), onchange: e => trying(e.target, async () => { await chosen({ sections: { [name]: e.target.checked } }); if (name === 'other') offer(); }) })), name === 'other' && shelves);
  };
  offer();
  return h('section', { class: 'setting' }, h('div', {}, h('h2', {}, t('sections_title')), h('p', { class: 'dim sm' }, t('sections_text'))), h('ul', { class: 'switches' }, Object.keys(SECTIONS).map(row)));
}

async function settingsPage(mine) {
  const data = await get('settings');
  const section = (title, text, parts, save, more) => {
    const said = h('p', { class: 'answer', role: 'status' });
    const box = h('form', { class: 'form', onsubmit: doing(async () => { const words = await save(box.elements, said); if (words !== said) { said.className = 'answer good'; said.textContent = words || t('saved'); } }, said) }, parts, h('div', { class: 'row' }, h('button', { class: 'btn' }, t('save')), more && more(() => box.elements, said)), said);
    return h('section', { class: 'setting' }, h('div', {}, h('h2', {}, title), text && h('p', { class: 'dim sm' }, text)), box);
  };
  const languages = Object.entries(about.languages), rights = data.rights || [], shelves = data.shelves || [];
  const allowed = rows => rows.map(r => h('li', {}, h('span', { class: 'ltr sm wraps' }, r.path), h('span', { class: 'sm has' }, sign(r.read ? 'ok' : 'ask', 'small'), h('span', {}, t(!r.read ? 'rights_no' : r.write ? 'rights_both' : 'rights_read')))));
  put(mine, h('div', { class: 'wrap' }, heading(t('settings')), h('section', { class: 'setting' }, h('div', {}, h('h2', {}, t('language'))), h('div', { class: 'form' }, opens(h('select', { class: 'inp', 'aria-label': t('language'), onchange: async e => { await post('settings', { language: e.target.value }); await speak(e.target.value); localStorage.setItem('desk-language', about.language); show(); } },
    languages.map(([id, name]) => h('option', { value: id, selected: id === about.language }, name)))))),
    sectionsSetting(data),
    h('section', { class: 'setting' }, h('div', {}, h('h2', {}, t('apps')), h('p', { class: 'dim sm' }, t('connections_text'))), h('div', { class: 'row' }, Object.entries(data.servers).filter(([, s]) => s.url).map(([id]) => h('a', { class: 'btn small', href: '#/app/' + id }, data.names_of[id])), h('a', { class: 'btn small quiet', href: '#/apps' }, t('settings_apps'), icon('fwd')))),
    h('section', { class: 'setting' }, h('div', {}, h('h2', {}, t('rights_title')), h('p', { class: 'dim sm' }, t('rights_text'))), h('ul', { class: 'plain' }, rights.length ? allowed(rights) : h('li', { class: 'dim' }, t('rights_none')))),
    shelves.length > 0 && h('section', { class: 'setting' }, h('div', {}, h('h2', {}, t('rights_library')), h('p', { class: 'dim sm' }, t('rights_library_text'))), h('ul', { class: 'plain' }, allowed(shelves))),
    section(t('folders_title'), t('folders_help'), h('textarea', { class: 'inp ltr', name: 'folders', rows: 2, 'aria-label': t('folders_title'), value: data.folders.map(f => f.join(' = ')).join('\n') }), f => {
      const lines = f.folders.value.split('\n').filter(l => l.trim()).map(l => l.split('=').map(x => x.trim())), odd = lines.find(l => l.length !== 2 || !l[0] || !l[1]);
      if (odd) throw new Wrong(t('folders_odd', { line: `\u2068${odd.join(' = ')}\u2069` }));
      return post('settings', { folders: lines }).then(() => '');
    }),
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
    h('section', { class: 'setting' }, h('div', {}, h('h2', {}, t('log')), h('p', { class: 'dim sm' }, t('log_settings'))), h('div', { class: 'row' }, h('a', { class: 'btn', href: '#/log' }, t('log_open')))),
    h('p', { class: 'sm dim colophon' }, t('version', { version: about.version }), h('span', {}, ' · '), out('https://github.com/AbdelmonemAwad/nas-mediacontrol', t('source')))));
}

async function leave(everyone) {
  await post('logout', { everyone });
  localStorage.removeItem('desk-session');
  session = '';
  about.signed_in = false;
  go('#/');
  show();
}
