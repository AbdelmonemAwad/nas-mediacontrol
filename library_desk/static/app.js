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

const page = document.getElementById('page'), head = document.getElementById('top'), word = document.getElementById('word');
let W = {}, about = {}, session = localStorage.getItem('desk-session') || '', turn = 0, timer = 0;

// ---- small tools

const t = (key, values = {}) => (typeof W[key] === 'string' ? W[key] : key).replace(/\{(\w+)\}/g, (all, name) => name in values ? values[name] : all);
const of = (group, key) => (W[group] || {})[key] || key;

/** An element. Text always goes in as text; an address only when it is http, https or a place on this page. */
function h(tag, given = {}, ...inside) {
  const e = document.createElement(tag);
  for (const [name, value] of Object.entries(given)) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith('on')) e.addEventListener(name.slice(2), value);
    else if (name === 'href') { if (/^(https?:\/\/|#\/|\/runner\.sh$)/.test(value)) e.setAttribute('href', value); }
    else if (name === 'value') e.value = value;
    else e.setAttribute(name, value === true ? '' : value);
  }
  e.append(...inside.flat().filter(x => x !== null && x !== undefined && x !== false && x !== ''));
  return e;
}
/** New contents for a box. What had the focus keeps it: what says the same in the same row, or in the row that stands there
 *  now, or outside the rows when it stood there. Something else only gets it when it took its place, as "Stop" does for
 *  "Start". Otherwise the page has it, since the next press would set off what nobody chose. */
function swap(box, ...parts) {
  const all = where => [...where.querySelectorAll('a[href], button, input, select, textarea, summary, [tabindex]')], rows = () => [...box.querySelectorAll('[data-row]')];
  const beside = row => row ? all(row) : all(box).filter(x => !x.closest('[data-row]'));
  const says = x => x.tagName + (x.name || '') + x.textContent.replace(/[\d.,]+/g, '').trim();   // the number in it may be another one now
  const had = document.activeElement, inside = had !== box && box.contains(had), row = inside ? had.closest('[data-row]') : null;
  const line = rows().indexOf(row), kind = inside ? beside(row).filter(x => x.tagName === had.tagName) : [], words = inside && says(had);
  const which = kind.filter(x => says(x) === words).indexOf(had), place = kind.indexOf(had);
  box.replaceChildren(...parts.flat().filter(Boolean));
  if (!inside || document.activeElement === had) return;
  const now = rows(), here = row && (now.find(x => x.dataset.row === row.dataset.row) || now[Math.min(line, now.length - 1)]);
  const left = row && !here ? [] : beside(here).filter(x => x.tagName === had.tagName);
  ((box.contains(had) && had) || left.filter(x => says(x) === words)[which] || (left.length === kind.length && left[place]) || page).focus({ preventScroll: true });
}
const bdi = text => h('bdi', {}, String(text));
const out = (href, text) => h('a', { href, target: '_blank', rel: 'noopener noreferrer', title: t('opens_new') }, text);

/** A sentence whose values keep their own direction. */
function sentence(key, values) {
  return t(key).split(/(\{\w+\})/).map(part => { const name = part.slice(1, -1); return part[0] === '{' && name in values ? bdi(values[name]) : part; });
}

class Wrong extends Error {}
const silent = h('p', { class: 'sheet note bad', role: 'status', hidden: true });   // stands above every page while the desk does not answer
page.before(silent);
function silence(on) {
  silent.textContent = of('errors', 'offline');
  silent.hidden = !on || !W.errors;
  if (!on) { clearInterval(silence.asks); silence.asks = 0; }
  else if (!silence.asks) silence.asks = setInterval(() => api('GET', 'health').catch(() => {}), 5000);   // not every page asks by itself
}
async function api(method, path, body) {
  let answer, data = {};
  try {
    const headers = { 'X-Desk-Session': session };
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    answer = await fetch('api/' + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
    data = await answer.json();
    silence(false);
  } catch {
    silence(true);
    throw new Wrong(of('errors', 'offline'));
  }
  if (answer.ok) return data;
  if (answer.status === 401 && about.signed_in) { about.signed_in = false; show(); }
  throw Object.assign(new Wrong(of('errors', data.error).replace('{detail}', data.detail || '')), { code: data.error });
}
const get = (path, values = {}) => api('GET', path + '?' + new URLSearchParams({ l: about.language, ...values }));
const post = (path, body = {}) => api('POST', path, body);

function tell(text, action, does) {
  clearTimeout(tell.timer);
  word.replaceChildren(h('div', {}, h('span', {}, text), action && h('button', { type: 'button', onclick: () => { word.replaceChildren(); does(); } }, action)));
  tell.timer = setTimeout(() => word.replaceChildren(), action ? 8000 : 4000);
}

/** Runs what a button does, with the button at rest until it is done and a sentence when it fails. It is not disabled,
 *  since a button that is disabled loses the focus. */
const doing = (what, answer) => async event => {
  event.preventDefault();
  const button = event.submitter || event.currentTarget;
  if (button.getAttribute('aria-disabled')) return;
  button.setAttribute('aria-disabled', 'true');
  if (answer) { answer.className = 'answer'; answer.textContent = ''; }
  try { await what(); }
  catch (error) {
    if (!(error instanceof Wrong)) throw error;
    if (answer) { answer.className = 'answer bad'; answer.textContent = error.message; } else tell(error.message);
  } finally { button.removeAttribute('aria-disabled'); }
};
const button = (text, what, given = {}) => h('button', { type: 'button', onclick: doing(what), ...given }, text);

function ask(text, yes, typed) {
  return new Promise(done => {
    const field = typed && h('input', { class: 'ltr', autocomplete: 'off', 'aria-label': typed });
    const box = h('dialog', {}, h('form', { method: 'dialog', onsubmit: e => { e.preventDefault(); if (!typed || field.value.trim() === typed) box.close('yes'); } }, h('p', {}, text), field,
      h('div', { class: 'row' }, h('button', { class: 'main' }, yes), h('button', { type: 'button', onclick: () => box.close('') }, t('cancel')))));
    box.addEventListener('close', () => { box.remove(); done(box.returnValue === 'yes'); });
    document.body.append(box);
    box.showModal();
  });
}

// ---- times

const place = () => about.language === 'ar' ? 'ar-AE-u-nu-latn-ca-gregory' : about.language;
const clock = at => new Date(at * 1000).toLocaleTimeString(place(), { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
function moment(at) {
  const day = new Date(at * 1000), back = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(at * 1000).setHours(0, 0, 0, 0)) / 864e5);
  const name = back === 0 ? t('today') : back === 1 ? t('yesterday') : back === -1 ? t('tomorrow')
    : day.toLocaleDateString(place(), back > 0 && back < 7 ? { weekday: 'long' } : { day: 'numeric', month: 'long', ...(Math.abs(back) > 300 && { year: 'numeric' }) });
  return t('at', { day: name, time: clock(at) });
}
function length(seconds) {
  if (seconds < 90) return t('seconds', { count: Math.round(seconds) });
  const minutes = Math.round(seconds / 60);
  return minutes < 90 ? t('minutes', { count: minutes }) : t('hours', { hours: Math.floor(minutes / 60), minutes: minutes % 60 });
}
const next = n => t('at', { day: n.day === 0 ? t('today') : n.day === 1 ? t('tomorrow') : of('weekdays', n.weekday), time: n.time });
const TONE = { running: 'live', starting: 'live', waiting: 'live', finished: 'good', up: 'good', failed: 'bad', unfinished: 'bad', lost: 'bad', down: 'bad', look: 'warn', missed: 'warn', skipped: 'warn', setup: 'warn', unreadable: 'warn', unread: 'warn', warnings: 'soft' };
const state = s => h('span', { class: 'state ' + (TONE[s] || 'soft') }, of('states', s));
const number = n => typeof n === 'number' ? n.toLocaleString('en') : n;

// ---- the frame

function go(where) { if (location.hash === where) show(); else location.hash = where; }

/** Repeats a look at the desk for as long as this page is the one shown and somebody can see it. */
function every(seconds, mine, look) {
  if (mine !== turn) return;   // another page was opened meanwhile, and the timer is its own
  clearTimeout(timer);
  timer = setTimeout(async () => {
    if (mine !== turn) return;
    if (!document.hidden) { try { await look(); } catch (error) { if (!(error instanceof Wrong)) throw error; } }
    if (mine === turn) every(seconds, mine, look);
  }, seconds * 1000);
}

function frame(here) {
  const link = (where, text) => h('a', { href: where, 'aria-current': here === where ? 'page' : null }, text);
  head.replaceChildren(h('a', { class: 'brand', href: '#/' }, h('img', { src: 'icon.svg', alt: '' }), t('name')),
    ...(about.signed_in ? [h('nav', {}, link('#/', t('home')), link('#/findings', t('findings')), link('#/add', t('add')), link('#/settings', t('settings')))] : []));
}

const PAGES = { '': homePage, findings: findingsPage, tool: toolPage, add: addPage, settings: settingsPage };
async function show(anew) {
  const mine = ++turn;
  clearTimeout(timer);
  const [, name = '', rest = ''] = location.hash.split('/');
  frame('#/' + name);
  document.title = t('name');
  if (!about.signed_in) { page.replaceChildren(about.set_up ? login() : setup()); return; }
  const slow = anew !== true && setTimeout(() => { if (mine === turn && shown !== mine) page.replaceChildren(h('p', { class: 'soft' }, t('loading'))); }, 250);
  try { await (PAGES[name] || homePage)(mine, decodeURIComponent(rest)); }
  catch (error) {
    if (!(error instanceof Wrong)) throw error;
    if (mine === turn && about.signed_in) page.replaceChildren(h('p', { class: 'bad' }, error.message), button(t('retry'), show));
  } finally { clearTimeout(slow); }
}
let shown = 0;   // the turn whose page stands there: it may still be waiting for its last piece
const put = (mine, ...parts) => { if (mine === turn) { shown = mine; swap(page, ...parts); } };

async function speak(language) {
  W = await api('GET', 'words/' + language);
  about.language = language;
  document.documentElement.lang = language;
  document.documentElement.dir = t('dir');
}

async function begin() {
  about = await api('GET', 'session');
  let language = localStorage.getItem('desk-language');
  if (!about.languages[language]) language = about.set_up ? about.language : navigator.languages.map(l => l.slice(0, 2)).find(l => about.languages[l]) || 'en';
  await speak(language);
  show();
}

// ---- password

const password = (label, name) => h('label', {}, label, h('input', { type: 'password', name, required: true, autocomplete: name === 'old' || name === 'now' ? 'current-password' : 'new-password' }));

function enter(answer) {
  session = answer.session;
  localStorage.setItem('desk-session', session);
  about.signed_in = about.set_up = true;
}

function setup() {
  const said = h('p', { class: 'answer', role: 'alert' });
  const choice = h('select', { onchange: async e => { await speak(e.target.value); localStorage.setItem('desk-language', about.language); show(); } },
    Object.entries(about.languages).map(([id, name]) => h('option', { value: id, selected: id === about.language }, name)));
  return h('form', { class: 'sheet narrow', onsubmit: doing(async () => {
    const form = page.querySelector('form').elements;
    if (form.first.value !== form.second.value) throw new Wrong(t('password_differs'));
    enter(await post('setup', { password: form.first.value, language: about.language }));
    go('#/');
  }, said) }, h('section', {}, h('h1', {}, t('setup_title')), h('p', {}, t('setup_text')), h('label', {}, t('language'), choice), password(t('password'), 'first'), password(t('password_again'), 'second'), said,
    h('div', { class: 'row' }, h('button', { class: 'main' }, t('start')))));
}

function login() {
  const said = h('p', { class: 'answer', role: 'alert' });
  return h('form', { class: 'sheet narrow', onsubmit: doing(async () => { enter(await post('login', { password: page.querySelector('form').elements.now.value })); show(); }, said) },
    h('section', {}, h('h1', {}, t('login_title')), password(t('password'), 'now'), said, h('div', { class: 'row' }, h('button', { class: 'main' }, t('login'))), h('p', { class: 'small soft' }, t('forgot'))));
}

// ---- home

async function start(tool, action) {
  if (action.effect === 'changes' && !await ask(t('confirm_changes', { action: action.label, changes: tool.changes || tool.about }), t('start'))) return false;
  if (action.effect === 'deletes' && !await ask(t('confirm_deletes', { name: tool.id }), t('start'), tool.id)) return false;
  await post('run', { id: tool.id, action: action.id, confirm: action.effect === 'deletes' ? tool.id : true });
  return true;
}
const busy = tool => ['running', 'starting', 'waiting'].includes(tool.state);

function when(tool) {
  const last = tool.last;
  return h('div', { class: 'when' },
    tool.since ? h('span', {}, sentence('running_since', { time: clock(tool.since) })) : last ? h('span', {}, t('last') + ' ', h('b', {}, moment(last.started || last.asked))) : tool.kind !== 'link' && tool.state !== 'new' && h('span', {}, t('never_ran')),
    tool.next && h('span', {}, t('next') + ' ', h('b', {}, next(tool.next))),
    tool.facts.map(f => h('span', {}, f.label + ' ', h('b', {}, bdi(number(f.value))))),
    tool.open > 0 && h('a', { href: '#/findings' }, t('open_count', { count: number(tool.open) })),
    tool.slow && h('span', { class: 'warn' }, t('takes_long')), tool.waits_for && h('span', {}, sentence('waits_for', { name: tool.waits_for })));
}

function toolRow(tool, again) {
  const act = !tool.on ? null : busy(tool) && !(tool.state === 'running' && !tool.main) ? button(t('stop'), async () => { await stop(tool); await again(); })
    : tool.main ? button(tool.main.label, async () => { if (await start(tool, tool.main)) await again(); }) : tool.page && h('a', { class: 'button', href: tool.page, target: '_blank', rel: 'noopener noreferrer' }, t('open_page'));
  return h('li', { 'data-row': tool.id }, h('div', {}, h('h2', {}, h('a', { href: '#/tool/' + tool.id }, bdi(tool.name))), state(tool.state), tool.new > 0 && h('a', { class: 'tag', href: '#/findings' }, `${number(tool.new)} ${t('new')}`)),
    h('div', { class: 'soft small' }, tool.about), when(tool), act && h('div', { class: 'do' }, act));
}
const stop = async tool => { if (tool.stop_warning && !await ask(tool.stop_warning, t('stop'))) return; await post('stop', { id: tool.id }); };

async function homePage(mine) {
  let before = '';
  const draw = async () => {
    const data = await get('home');
    const same = JSON.stringify({ ...data, now: 0, clock: 0 });
    if (same === before || mine !== turn) return;
    before = same;
    const used = data.tools.filter(x => x.on), rest = data.tools.filter(x => !x.on), check = used.find(x => x.state === 'setup');
    const bad = used.filter(x => ['down', 'unreadable', 'unread', 'not_connected'].includes(x.state) || data.troubles.some(y => y.id === x.id));
    const lines = [data.new > 0 && [t('head_new', { count: number(data.new) })], data.open > 0 && [t('head_open', { count: number(data.open) })], ...bad.map(x => sentence('head_trouble', { name: x.name, state: of('states', x.state) }))].filter(Boolean);
    const title = check ? [t('first_step')] : lines.length ? lines.flatMap((x, i) => i ? [' ', ...x] : x) : [t(used.some(x => x.last) ? 'all_well' : 'nothing_yet')];
    const open = page.querySelector('details')?.open;
    put(mine, h('h1', {}, title), check && h('p', {}, h('a', { class: 'button', href: '#/settings' }, t('first_step_go'))),
      data.notes.map(n => h('p', { class: 'sheet note warn' }, sentence('note_' + n.code, { file: n.file, detail: n.detail }))),
      h('ul', { class: 'tools sheet' }, used.map(x => toolRow(x, draw))),
      rest.length && h('details', { class: 'unused', open }, h('summary', {}, `${t('not_used')} (${rest.length})`), h('ul', { class: 'tools sheet' }, rest.map(x => toolRow(x, draw)))));
  };
  await draw();
  every(5, mine, draw);
}

// ---- findings

const chosen = { level: 'high', tool: '', text: '', fresh: false, aside: false, many: 100 };

async function findingsPage(mine) {
  chosen.many = 100;
  let data, asked = 0;
  const key = r => [r.tool, r.group, r.id].join(' ');
  const list = h('div', { class: 'sheet' }), filters = h('div', { class: 'filters' }), title = h('h1', {}, t('findings')), made = h('p', { class: 'soft small' });
  const read = async () => {
    const n = ++asked, found = await get('findings', { levels: chosen.level, tool: chosen.tool, aside: chosen.aside ? 1 : 0 });
    if (mine !== turn || n !== asked) return;   // only the last answer belongs to what is chosen now
    data = found;
    made.textContent = data.made ? t('made', { time: moment(data.made) }) : '';
    choices();
    draw();
  };
  const pick = change => async () => { Object.assign(chosen, change, { many: 100 }); await read(); };
  const search = h('input', { type: 'search', value: chosen.text, placeholder: t('search'), 'aria-label': t('search'), oninput: () => { chosen.text = search.value; chosen.many = 100; draw(); } });
  const choices = () => {
    const fresh = chosen.aside ? [] : [(chosen.fresh || data.rows.some(r => r.new)) && button(t('only_new'), async () => { chosen.fresh = !chosen.fresh; choices(); draw(); }, { 'aria-pressed': String(chosen.fresh) }),
      data.new > 0 && button(t('mark_seen'), async () => { await post('seen'); chosen.fresh = false; await read(); }, { class: 'plain' })];
    swap(filters, ['high', 'medium', 'info'].map(l => button(`${of('levels', l)}${chosen.aside ? '' : ' ' + number(data.counts[l])}`, pick({ level: l, aside: false }), { 'aria-pressed': String(!chosen.aside && chosen.level === l) })),
      button(t('aside'), pick({ aside: true }), { 'aria-pressed': String(chosen.aside) }),
      data.sources.length > 1 && h('select', { 'aria-label': t('all_tools'), onchange: e => pick({ tool: e.target.value })() }, h('option', { value: '' }, t('all_tools')), data.sources.map(s => h('option', { value: s.id, selected: s.id === chosen.tool }, s.name))), fresh, search);
  };
  const leave = (row, days) => async () => {
    const { before } = await post('aside', { tool: row.tool, group: row.group, id: row.id, ...(days && { days }) });
    if (data.rows.includes(row)) {
      data.rows.splice(data.rows.indexOf(row), 1);
      data.counts[row.level]--;
      if (row.new) data.new--;
      choices();
      draw();
    } else if (mine === turn) await read();   // the list was read again meanwhile
    tell(t('left_out', { title: `\u2068${row.title}\u2069` }), t('undo'), async () => { await post('back', { tool: row.tool, group: row.group, id: row.id, before }); if (mine === turn) await read(); });
  };
  const draw = () => {
    const wanted = chosen.text.trim().toLocaleLowerCase();
    const rows = data.rows.filter(r => (!wanted || (r.title + ' ' + (r.file || '')).toLocaleLowerCase().includes(wanted)) && (!chosen.fresh || chosen.aside || r.new));
    if (!rows.length) { swap(list, h('p', { class: 'empty' }, chosen.aside && !data.rows.length ? t('aside_none') : data.sources.length ? t('clean') : t('no_result'))); return; }
    swap(list, h('ul', { class: 'list' }, rows.slice(0, chosen.many).map(r => chosen.aside
      ? h('li', { 'data-row': key(r) }, h('div', {}, h('span', { class: 'title' }, r.title ? bdi(r.title) : t('nameless', { id: r.id })), ' ', h('span', { class: 'soft' }, bdi(r.where)), h('div', { class: 'soft small' }, r.until ? t('until', { time: moment(r.until) }) : t('for_good'))),
          h('div', { class: 'do' }, button(t('put_back'), async () => { await post('back', { tool: r.tool, group: r.group, id: r.id }); await read(); })))
      : h('li', { 'data-row': key(r) }, h('div', {}, h('span', { class: 'title' }, bdi(r.title)), ' ', h('span', { class: 'soft' }, bdi(r.where)), r.new && h('span', { class: 'tag' }, t('new')),
          r.notes.map(n => h('div', { class: 'why' }, h('b', {}, n.name), ' ', n.text)), r.file && h('div', { class: 'file' }, bdi(r.file))),
          h('div', { class: 'do' }, button(t('right'), leave(r), { title: t('right_help') }), button(t('later'), leave(r, 30), { title: t('later_help') }),
            r.link && h('a', { class: 'button', href: r.link, target: '_blank', rel: 'noopener noreferrer' }, r.server ? t('open_in', { name: r.server }) : t('open')))))),
      rows.length > chosen.many ? h('p', { class: 'empty' }, button(t('more', { count: Math.min(100, rows.length - chosen.many) }), async () => { chosen.many += 100; draw(); })) : '');
  };
  put(mine, title, made, filters, list);
  await read();
}

// ---- one tool

function field(label, given, help) {
  const { options, ...rest } = given;
  const input = options ? h('select', rest, options.map(([value, text]) => h('option', { value, selected: value === given.value }, text))) : rest.rows ? h('textarea', rest) : h('input', rest);
  return h('label', {}, label, help && h('span', { class: 'help' }, help), input);
}
const tick = (label, given) => h('label', { class: 'check' }, h('input', { type: 'checkbox', ...given }), label);
const copy = (text, label) => h('div', {}, label && h('div', { class: 'small soft' }, label), h('pre', {}, text), h('div', { class: 'row' }, button(t('copy'), async () => {
  const box = h('textarea', { class: 'ltr', readonly: true, value: text });   // the clipboard of the browser is closed to a page without https
  if (navigator.clipboard) await navigator.clipboard.writeText(text);
  else { document.body.append(box); box.select(); document.execCommand('copy'); box.remove(); }
  tell(t('copied'));
})));

async function toolPage(mine, id) {
  let tool = await get('tool', { id });
  const top = h('div'), output = h('pre', { class: 'wrap', tabindex: '0' }), runs = h('section', { class: 'sheet' });
  // The page is made for one state. In another one it is made anew, but not while somebody is filling something in.
  const shape = () => [tool.connected, tool.on, !!tool.fell].join(), made = shape();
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
    if (!tool.on || tool.kind === 'link') return;
    const said = await get('output', { id });
    const low = output.scrollTop + output.clientHeight > output.scrollHeight - 30;
    if (output.textContent !== (said.text || t('output_none'))) { output.textContent = said.text || t('output_none'); if (low) output.scrollTop = output.scrollHeight; }
  };
  const drawTool = () => {
    swap(top, h('h1', {}, bdi(tool.name), state(tool.state)), h('p', {}, tool.about), when(tool),
      tool.on && (tool.actions.some(a => a.offered) || busy(tool)) ? h('div', { class: 'row' }, busy(tool) && !(tool.state === 'running' && !tool.connected) ? button(t('stop'), async () => { await stop(tool); await again(); })
        : tool.actions.filter(a => a.offered).map((a, i) => button(a.label, async () => { if (await start(tool, a)) await again(); }, { class: i ? '' : 'main' }))) : '',
      tool.page ? h('p', {}, out(tool.page, t('open_page'))) : '', !tool.on ? h('div', { class: 'row' }, button(t('turn_on'), async () => { await post('configure', { id, on: true }); await again(); }, { class: 'main' })) : '');
    runs.hidden = !tool.runs.length;
    runs.replaceChildren(h('h2', {}, t('history')), h('div', { class: 'scroll' }, h('table', {}, tool.runs.map(r => h('tr', {}, h('td', {}, moment(r.started || r.asked)), h('td', {}, state(r.state)), h('td', {}, r.action, ' ', h('span', { class: 'soft' }, of('by', r.by))),
      h('td', { class: 'soft' }, r.started && r.ended ? length(r.ended - r.started) : '', r.why ? ' ' + of('why', r.why) : '', r.exit ? ` (${r.exit})` : ''))))));
  };
  const form = (title, parts, save, given = {}) => {
    const said = h('p', { class: 'answer', role: 'status' });
    const touched = () => box.classList.add('changed'), box = h('form', { oninput: touched, onchange: touched, onsubmit: doing(async () => { await save(box.elements); box.classList.remove('changed'); said.className = 'answer good'; said.textContent = t('saved'); await again(); }, said) },
      parts, h('div', { class: 'row' }, h('button', {}, t('save'))), said);
    return h('section', { class: 'sheet', ...given }, h('h2', {}, title), box);
  };
  const planned = tool.actions.filter(a => a.effect !== 'deletes'), plan = tool.schedule, here = clock(Date.now() / 1000), late = Math.abs(minutes(here) - minutes(tool.clock));
  put(mine, h('p', { class: 'small' }, h('a', { href: '#/' }, t('back_home'))), top, h('p'),
    tool.fell && h('section', { class: 'sheet' }, h('h2', {}, t('fell_title')), h('p', {}, t('fell_text')), tool.fell.map(f => h('p', {}, t('fell_row', { label: f.label, was: number(f.was), now: number(f.now) }))),
      h('div', { class: 'row' }, button(t('take'), async () => { await post('held', { tool: id, accept: true }); await again(); }), button(t('drop'), async () => { await post('held', { tool: id, accept: false }); await again(); }))),
    tool.on && tool.kind !== 'link' && h('section', { class: 'sheet' }, h('h2', {}, t('output')), output),
    tool.on && planned.length > 0 && form(t('schedule'), [h('p', { class: 'soft small' }, late > 5 && late < 1435 ? t('clock_differs', { time: tool.clock, here }) : t('clock', { time: tool.clock })),
      tick(t('schedule_on'), { name: 'on', checked: plan.on }), planned.length > 1 && field(t('what'), { name: 'action', value: plan.action, options: planned.map(a => [a.id, a.label]) }), field(t('time'), { type: 'time', name: 'time', value: plan.time, required: true }),
      h('fieldset', {}, h('legend', {}, t('days')), h('div', { class: 'days' }, [0, 1, 2, 3, 4, 5, 6].map(d => tick(of('weekdays', d), { name: 'day' + d, checked: plan.days.includes(d) }))))],
      f => post('configure', { id, schedule: { on: f.on.checked, action: planned.length > 1 ? f.action.value : planned[0].id, time: f.time.value, days: [0, 1, 2, 3, 4, 5, 6].filter(d => f['day' + d].checked) } })),
    tool.on && tool.settings.length > 0 && form(t('tool_settings'), tool.settings.map(s => s.type === 'switch' ? tick(s.label, { name: s.key, checked: s.value === 'true' })
      : field(s.label, { name: s.key, value: s.value, ...(s.type === 'choice' ? { options: s.choices.map(c => [c, c]) } : { type: s.type === 'number' ? 'number' : 'text', min: s.min, max: s.max }) }, s.help)),
      f => post('configure', { id, values: Object.fromEntries(tool.settings.map(s => [s.key, s.type === 'switch' ? f[s.key].checked : f[s.key].value])) })),
    tool.compose && h('section', { class: 'sheet' }, h('h2', {}, t('connect_title'), tool.connected && h('span', { class: 'state good' }, t('connected'))), h('details', { open: !tool.connected && tool.on }, h('summary', {}, t('details')), h('p', {}, t('connect_text')),
      h('ol', {}, [1, 2, 3].map(n => h('li', {}, t('connect_' + n)))), h('div', { class: 'row' }, h('a', { class: 'button', href: '/runner.sh', download: 'runner.sh' }, t('download'))), copy(tool.compose, t('lines')), h('p', { class: 'soft small' }, t('connect_note')),
      button(t('new_token'), async () => { if (await ask(t('new_token_ask'), t('new_token'))) { await post('token', { id }); show(); } }, { class: 'plain' }))),
    tool.on && tool.watch && form(t('log_title'), [h('p', {}, t('log_text')), field(t('log_path'), { name: 'log', value: tool.log, class: 'ltr', placeholder: '/volume1/docker/kometa/config/logs/meta.log' })], f => post('configure', { id, log: f.log.value })),
    tool.files && h('section', { class: 'sheet' }, h('h2', {}, t('files_title')), h('p', {}, t('files_text')), copy(tool.files.map(f => '      - url: ' + f).join('\n')), h('p', { class: 'soft small' }, t('files_note'))),
    tool.ignore && h('section', { class: 'sheet' }, h('h2', {}, t('import_title')), h('p', {}, t('import_text')), h('label', {}, t('import_choose'), h('input', { type: 'file', accept: '.json,application/json', onchange: async e => {
      try { tell(t('imported', { count: (await post('import', { tool: id, table: JSON.parse(await e.target.files[0].text()) })).count })); } catch (error) { tell(error instanceof Wrong ? error.message : of('errors', 'not_a_list')); }
      e.target.value = '';
    } }))),
    tool.published && h('section', { class: 'sheet' }, h('details', {}, h('summary', {}, t('published_title')), h('p', {}, t('published_text')), copy(tool.published))),
    runs,
    h('p', { class: 'small soft' }, tool.home && out(tool.home, t('project')), tool.written_for && ' ' + t('written_for', { version: tool.written_for })),
    h('div', { class: 'row' }, tool.on && tool.kind !== 'program' && button(t('stop_using'), async () => { await post('configure', { id, on: false }); await again(); }, { class: 'plain' }),
      !tool.shipped && button(t('remove'), async () => { if (await ask(t('remove_ask', { name: tool.name }), t('remove'))) { await post('remove', { id }); go('#/'); } }, { class: 'plain bad' })));
  await draw();
  output.scrollTop = output.scrollHeight;
  every(4, mine, again);
}
const minutes = text => Number(text.slice(0, 2)) * 60 + Number(text.slice(3, 5));

// ---- add a tool

async function addPage(mine) {
  const rest = h('div'), said = h('p', { class: 'answer', role: 'status' });
  let asked = 0;   // an answer that comes late does not replace a form that was opened since
  const address = h('input', { name: 'address', class: 'ltr', required: true, placeholder: 'https://github.com/…', inputmode: 'url' });
  put(mine, h('h1', {}, t('add')), h('section', { class: 'sheet' }, h('p', {}, t('add_intro')),
    h('form', { onsubmit: doing(async () => {
      const n = ++asked, found = await post('read', { address: address.value });
      if (n !== asked) return;
      if (found.here) { rest.replaceChildren(h('section', { class: 'sheet' }, h('p', {}, t('is_here')), h('a', { class: 'button', href: '#/tool/' + found.id }, t('details')))); return; }
      rest.replaceChildren(found.ready ? readyForm(found) : handForm(found.id, found.description, t('guess_text')));
    }, said) }, h('label', {}, t('address_github'), address), h('div', { class: 'row' }, h('button', { class: 'main' }, t('read')), button(t('by_hand'), async () => { asked++; rest.replaceChildren(handForm('', {}, '')); })), said)), rest);
}

async function added(id, name, description) {
  await post('add', { id, description });
  tell(t('added', { name }));
  go('#/tool/' + id);
}

function will(actions) {
  return h('div', {}, h('h2', {}, t('will_run')), h('table', {}, actions.map(a => h('tr', {}, h('td', {}, a.label), h('td', {}, h('code', { class: 'ltr' }, a.command)), h('td', {}, of('effects', a.effect))))), h('p', { class: 'soft small' }, t('said_by_author')));
}

function readyForm(found) {
  const d = found.description, said = h('p', { class: 'answer', role: 'alert' }), id = h('input', { class: 'ltr', value: found.id, required: true });
  return h('section', { class: 'sheet' }, h('h2', {}, bdi(d.name)), h('p', {}, d.about), d.changes && h('p', {}, h('b', {}, t('tool_changes') + ': '), d.changes), h('p', {}, t('ready_text')), d.actions.length > 0 && will(d.actions),
    h('form', { onsubmit: doing(() => added(id.value.trim(), d.name, found.table), said) }, h('label', {}, t('tool_id'), h('span', { class: 'help' }, t('tool_id_help')), id), said, h('div', { class: 'row' }, h('button', { class: 'main' }, t('add_it')))));
}

function handForm(id, guess, intro) {
  const said = h('p', { class: 'answer', role: 'alert' });
  const kind = h('select', { name: 'kind', onchange: () => fit() }, ['container', 'watch', 'link'].map(k => h('option', { value: k }, of('kinds', k)))), help = h('p', { class: 'soft small' });
  const only = (kinds, part) => { part.dataset.kinds = kinds; return part; };
  const parts = [
    field(t('tool_name'), { name: 'name', value: guess.name || '', required: true, maxlength: 60 }), field(t('tool_id'), { name: 'id', value: id, class: 'ltr', required: true, pattern: '[a-z][a-z0-9\\-]*' }, t('tool_id_help')),
    field(t('about'), { name: 'about', value: guess.about || '', required: true, maxlength: 300 }), field(t('home_address'), { name: 'home', value: guess.home || '', class: 'ltr', inputmode: 'url' }),
    only('container', field(t('image'), { name: 'image', value: guess.image || '', class: 'ltr', 'data-need': '1' })), only('container', field(t('command'), { name: 'command', value: guess.command || '', class: 'ltr', 'data-need': '1' }, guess.awkward ? t('awkward') : '')),
    only('container', field(t('effect'), { name: 'effect', value: 'changes', options: ['none', 'changes', 'deletes'].map(e => [e, of('effects', e)]) }, t('effect_help'))), only('container', field(t('changes'), { name: 'changes', 'data-need': '1', maxlength: 300 })),
    only('watch', field(t('started_text'), { name: 'started', class: 'ltr', maxlength: 200 }, t('started_help'))), only('container watch', field(t('finished_text'), { name: 'finished', class: 'ltr', maxlength: 200 }, t('plain_text'))), only('container watch', field(t('failed_text'), { name: 'failed', class: 'ltr', maxlength: 200 }, t('plain_text'))),
    only('link container watch', field(t('page'), { name: 'page', class: 'ltr', inputmode: 'url', placeholder: 'http://192.168.1.10:8080' }))];
  const fit = () => {
    help.textContent = of('kinds_help', kind.value);
    for (const part of parts) {
      if (!part.dataset.kinds) continue;
      part.hidden = !part.dataset.kinds.split(' ').includes(kind.value);
      const input = part.querySelector('input, select');
      input.required = !part.hidden && (!!input.dataset.need || kind.value === 'link' && input.name === 'page');
    }
  };
  const form = h('form', { onsubmit: doing(async () => {
    const f = form.elements, table = { name: f.name.value, about: f.about.value };
    for (const key of ['home', 'page']) if (f[key].value.trim()) table[key] = f[key].value.trim();
    if (kind.value !== 'link') table.result = Object.fromEntries((kind.value === 'watch' ? ['started', 'finished', 'failed'] : ['finished', 'failed']).filter(k => f[k].value.trim()).map(k => [k, f[k].value.trim()]));
    if (kind.value === 'watch') table.watch = { file: 'log' };
    if (kind.value === 'container') Object.assign(table, { changes: f.changes.value, run: { in: 'container', image: f.image.value.trim() }, actions: [{ id: 'run', label: t('start'), command: f.command.value.trim(), effect: f.effect.value }] });
    await added(f.id.value.trim(), table.name, table);
  }, said) }, h('label', {}, t('kind'), kind), help, parts, said, h('div', { class: 'row' }, h('button', { class: 'main' }, t('add_it'))));
  fit();
  return h('section', { class: 'sheet' }, intro && h('p', {}, intro), form);
}

// ---- settings

async function settingsPage(mine) {
  const [data, log] = await Promise.all([get('settings'), get('journal')]);
  const section = (title, text, parts, save, more) => {
    const said = h('p', { class: 'answer', role: 'status' });
    const box = h('form', { onsubmit: doing(async () => { const words = await save(box.elements); said.className = 'answer good'; said.textContent = words || t('saved'); }, said) }, parts, h('div', { class: 'row' }, h('button', {}, t('save')), more && more(() => box.elements, said)), said);
    return h('section', { class: 'sheet' }, h('h2', {}, title), text && h('p', { class: 'soft' }, text), box);
  };
  const languages = Object.entries(about.languages);
  const server = name => {
    const s = data.servers[name], label = name[0].toUpperCase() + name.slice(1);
    return section(label, '', [field(t('server_url'), { name: 'url', value: s.url, class: 'ltr', inputmode: 'url', placeholder: name === 'radarr' ? 'http://127.0.0.1:7878' : 'http://127.0.0.1:8989' }),
      field(t('server_key'), { name: 'key', type: 'password', class: 'ltr', autocomplete: 'off' }, s.key_set ? t('key_set') : ''), field(t('server_page'), { name: 'page', value: s.page, class: 'ltr', inputmode: 'url' }, t('server_page_help'))],
      async f => { const kept = await post('settings', { [name]: { url: f.url.value, key: f.key.value, page: f.page.value } }); f.key.value = ''; data.servers = kept.servers; },
      (f, said) => button(t('test'), async () => {
        said.className = 'answer soft'; said.textContent = t('loading');
        try { const found = await post('test', { server: name, url: f().url.value, key: f().key.value }); said.className = 'answer ' + (found.code === 'ok' ? 'good' : 'bad'); said.textContent = of('tests', found.code).replace('{detail}', found.detail); }
        catch (error) { said.className = 'answer bad'; said.textContent = error.message; }
      }));
  };
  put(mine, h('h1', {}, t('settings')), h('section', { class: 'sheet' }, h('h2', {}, t('language')), h('select', { 'aria-label': t('language'), onchange: async e => { await post('settings', { language: e.target.value }); await speak(e.target.value); localStorage.setItem('desk-language', about.language); show(); } },
    languages.map(([id, name]) => h('option', { value: id, selected: id === about.language }, name)))),
    h('p', { class: 'soft' }, t('servers_text')), server('radarr'), server('sonarr'),
    section(t('collections'), '', field(t('collection_language'), { name: 'language', value: data.collection_language, options: languages }, t('collection_language_help')), f => post('settings', { collection_language: f.language.value }).then(() => '')),
    section(t('message'), t('message_text'), [tick(t('message_on'), { name: 'on', checked: data.message.on }), field(t('message_url'), { name: 'url', value: data.message.url, class: 'ltr', inputmode: 'url' }), field(t('time'), { name: 'time', type: 'time', value: data.message.time, required: true })],
      f => post('settings', { message: { on: f.on.checked, url: f.url.value.trim(), time: f.time.value } }).then(() => ''), (f, said) => button(t('message_send_test'), async () => {
        await post('settings', { message: { on: f().on.checked, url: f().url.value.trim(), time: f().time.value } });
        const { sent } = await post('test-message'); said.className = 'answer ' + (sent ? 'good' : 'bad'); said.textContent = t(sent ? 'message_sent' : 'message_not_sent');
      })),
    section(t('reach'), '', [field(t('names'), { name: 'names', rows: 3, class: 'ltr', value: data.names.join('\n') }, t('names_help')), field(t('desk_address'), { name: 'address', value: data.address, class: 'ltr', placeholder: location.origin }, t('desk_address_help'))],
      f => post('settings', { names: f.names.value.split('\n'), address: f.address.value.trim() }).then(() => '')),
    section(t('access'), '', [password(t('old_password'), 'old'), password(t('new_password'), 'new')], async f => { enter(await post('password', { old: f.old.value, new: f.new.value })); f.old.value = f.new.value = ''; return t('changed_password'); }),
    h('div', { class: 'row' }, button(t('logout'), () => leave(false)), button(t('logout_everyone'), () => leave(true))), h('p'),
    h('section', { class: 'sheet' }, h('details', {}, h('summary', {}, t('journal')), h('div', { class: 'scroll' }, h('table', {}, log.rows.map(r => h('tr', {}, h('td', {}, moment(r.at)), h('td', {}, of('journal_whats', r.what)), h('td', {}, bdi(r.tool || r.server || '')), h('td', {}, r.state ? of('states', r.state) : ''))))))),
    h('p', { class: 'small soft' }, t('version', { version: about.version }), ' ', out('https://github.com/AbdelmonemAwad/plex-library-check', t('source'))));
}

async function leave(everyone) {
  await post('logout', { everyone });
  localStorage.removeItem('desk-session');
  session = '';
  about.signed_in = false;
  go('#/');
  show();
}

window.addEventListener('hashchange', () => { show(); page.focus({ preventScroll: true }); window.scrollTo(0, 0); });
begin().catch(() => page.replaceChildren(h('p', { class: 'bad' }, 'Library Desk does not answer. Reload the page to try again.')));
