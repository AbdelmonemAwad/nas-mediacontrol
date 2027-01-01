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

const page = document.getElementById('page'), side = document.getElementById('side'), word = document.getElementById('word');
let W = {}, about = {}, session = localStorage.getItem('desk-session') || '', turn = 0, timer = 0;

// ---- small tools

const t = (key, values = {}) => (typeof W[key] === 'string' ? W[key] : key).replace(/\{(\w+)\}/g, (all, name) => name in values ? values[name] : all);
const of = (group, key) => (W[group] || {})[key] ?? key;   // some words are empty on purpose
/** Why something was not done. A reason can come from a check beforehand or from the work itself, and both have their words. */
const because = (code, detail = '', first = 'errors', then = 'cannot') => (!detail && code === 'server_said' ? of('faults', code) + t('full_stop') : of(first, code) === code ? of(then, code) : of(first, code)).replace('{detail}', detailed(code, detail));
/** What a reason names beside its words. The servers know languages by their English names. */
const detailed = (code, detail) => code !== 'odd_language' || !detail ? detail || '' : detail.split(' \u00b7 ').map(x => { const [of_, names] = x.includes(': ') ? x.split(': ') : ['', x]; return (of_ && of_ + colon()) + listed(names.split(', ').map(tongue)); }).join(' \u00b7 ');
/** Between two sentences, and after a word that a value follows: not every language has a space there. */
const gap = () => t('gap'), colon = () => t('colon');
/** Words with elements in the places of the names in brackets. */
const woven = (text, parts) => text.split(/(\{\w+\})/).map(x => { const part = x[0] === '{' && parts[x.slice(1, -1)]; return typeof part === 'function' ? part() : part || x; });   // a function where a language may need it twice: an element stands only in one place
const phrase = (key, parts) => woven(t(key), parts);
/** A number with its noun: Arabic has six forms of it, English two. `values`: what else stands in the words. */
function many(what, count, values = {}) {
  const forms = (W.counted || {})[what] || {}, rule = new Intl.PluralRules(about.language || 'en').select(count), all = { count: number(count), ...values };
  return (forms[rule] || forms.other || '{count}').replace(/\{(\w+)\}/g, (whole, name) => name in all ? all[name] : whole);
}

/** An element. Text always goes in as text; an address only when it is http, https or a place on this page. Sizes are set
 *  through the style of the element, since the page allows no style in its markup. */
function h(tag, given = {}, ...inside) {
  const e = document.createElement(tag);
  for (const [name, value] of Object.entries(given)) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith('on')) e.addEventListener(name.slice(2), value);
    else if (name === 'href') { if (/^(https?:\/\/|#\/|\/runner\.sh$)/.test(value)) e.setAttribute('href', value); }
    else if (name === 'value') e.value = value;
    else if (name === 'css') for (const [what, size] of Object.entries(value)) e.style.setProperty(what, size);
    else e.setAttribute(name, value === true ? '' : value);
  }
  e.append(...inside.flat(9).filter(x => x !== null && x !== undefined && x !== false && x !== ''));
  return e;
}
const ICONS = {
  home: 'M4 11 12 4l8 7M6 9.5V20h4.5v-5h3v5H18V9.5',
  fix: 'M14.5 6.5a4 4 0 0 1 5-1l-2.6 2.6.5 2 2 .5 2.1-2.1a4 4 0 0 1-5.6 4.4L9 20a2.1 2.1 0 0 1-3-3l7.1-6.9a4 4 0 0 1 1.4-3.6Z',
  saga: 'M4 5h4v14H4zM10 5h4v14h-4zM16.2 5.6l3.8-.9 3 13.6-3.8.9z',
  down: 'M12 4v11m-4.5-4L12 15.5l4.5-4.5M5 20h14',
  moon: 'M19.5 14.5A8 8 0 0 1 9.5 4.5a8 8 0 1 0 10 10Z',
  disk: 'M4 7c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3Zm0 0v10c0 1.7 3.6 3 8 3s8-1.3 8-3V7M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3',
  tools: 'M4 4h7v7H4zM13 13h7v7h-7zM4 13h7v7H4zM16.5 4v7M13 7.5h7',
  gear: 'M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6Zm0-5.5v2.3m0 12.4v2.3m8.5-8.5h-2.3M5.8 12H3.5m14.5-6-1.6 1.6M7.6 16.4 6 18m12 0-1.6-1.6M7.6 7.6 6 6',
  arrow: 'M19 12H5m5-5-5 5 5 5',
  check: 'm5 12.5 4.5 4.5L19 7.5',
  cross: 'm7 7 10 10M17 7 7 17',
  play: 'M8 5.5v13l10-6.5z',
  search: 'M11 5a6 6 0 1 0 0 12 6 6 0 0 0 0-12Zm4.5 10.5L20 20',
  tag: 'M4 4h7l9 9-7 7-9-9zM8 8h.01',
  stop: 'M7 7h10v10H7z',
  open: 'M9 5h10v10M19 5 6 18',
  back: 'M5 12h14m-5-5 5 5-5 5',
  clock: 'M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16Zm0 4v4l3 2',
  shield: 'M12 3.5 5 6v5.5c0 4.3 2.9 7.6 7 9 4.1-1.4 7-4.7 7-9V6zM9 12l2.2 2.2L15.2 10',
  watch: 'M12 3.5 5 6v5.5c0 4.3 2.9 7.6 7 9 4.1-1.4 7-4.7 7-9V6zM12 8.5v4M12 15.6h.01',
  pause: 'M8.5 6v12M15.5 6v12',
  plus: 'M12 5v14M5 12h14',
  flow: 'M7.5 4v13m-3.5-3.5L7.5 17l3.5-3.5M16.5 20V7M13 10.5 16.5 7l3.5 3.5',
  log: 'M6 3.5h9l3.5 3.5v13.5H6zM9.5 9.5h5M9.5 13h5.5M9.5 16.5h3.5',
  unfold: 'm6 9.5 6 6 6-6',
  fold: 'm6 14.5 6-6 6 6',
  fwd: 'm14.5 6-6 6 6 6',
  more: 'M5.5 12h.01M12 12h.01M18.5 12h.01',
  again: 'M19 12a7 7 0 1 1-2.2-5.1M19 4.5V9h-4.5',
  up: 'M12 19V5m-5 5 5-5 5 5',
  fall: 'M12 5v14m-5-5 5 5 5-5',
  crate: 'M4 8.5h16M5 8.5V19h14V8.5M5 8.5 7 5h10l2 3.5M10 12.5h4',
  odd: 'M12 7v6M12 16.8h.01',
  ask: 'M9.2 9.3a2.9 2.9 0 1 1 4.3 2.6c-1 .6-1.5 1.2-1.5 2.3M12 17.3h.01',
  same: 'M7 9.5h10M7 14.5h10',
  heed: 'M12 4 21 19.5H3zM12 10v4.5M12 17h.01',
  lock: 'M6.5 11h11v8.5h-11zM8.5 11V8a3.5 3.5 0 0 1 7 0v3',
  you: 'M12 5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7ZM5.5 19.5c.8-3 3.3-4.5 6.5-4.5s5.7 1.5 6.5 4.5',
  self: 'M5 7.5h14v10H5zM9 11v2.5M15 11v2.5M12 7.5V4.5',
  copy: 'M9 9h10.5v10.5H9zM15 9V4.5H4.5V15H9',
  move: 'M4 7h6l2 2h8v10H4zM12 11.5v5m-2.3-2.2 2.3 2.3 2.3-2.3',
  bin: 'M5 7h14M9.5 7V4.5h5V7M7 7l.8 12.5h8.4L17 7',
  apps: 'M12 3.5 19.5 8v8L12 20.5 4.5 16V8zM4.5 8l7.5 4.2L19.5 8M12 12.2v8.3',
  slow: 'M5 17a7.5 7.5 0 1 1 14 0M12 13.5 9 9.5M4 20h16',
  falls: 'M7 5v14m-3.5-3.5L7 19l3.5-3.5M13 7h7M13 12h5M13 17h3',
  rises: 'M7 19V5M3.5 8.5 7 5l3.5 3.5M13 7h3M13 12h5M13 17h7',
  film: 'M4 5h16v14H4zM8 5v14M16 5v14M4 9.7h4M4 14.3h4M16 9.7h4M16 14.3h4',
  series: 'M4 8h16v10.5H4zM8.5 4 12 8l3.5-4M9 21h6',
  music: 'M9.5 17.3V6.2L19 4.3v10.9M9.5 17.3a2.6 2.6 0 1 1-5.2 0 2.6 2.6 0 0 1 5.2 0ZM19 15.2a2.6 2.6 0 1 1-5.2 0 2.6 2.6 0 0 1 5.2 0Z',
  video: 'M3.5 7h11.5v10H3.5zM15 10.7l5.5-3.2v9L15 13.3'
};
const drawn = (tag, given) => { const e = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const [k, v] of Object.entries(given)) e.setAttribute(k, v); return e; };
/** One of the drawings above. The arrows are drawn for a page that is read from the right, and turn round on another one. */
function icon(name) {
  const box = drawn('svg', { viewBox: '0 0 24 24', class: ['arrow', 'back', 'fwd'].includes(name) ? 'i turns' : 'i', 'aria-hidden': 'true' });
  box.append(drawn('path', { d: ICONS[name] }));
  return box;
}
/** New contents for a box. What had the focus keeps it: what says the same in the same row, or in the row that stands there
 *  now, or outside the rows when it stood there. Something else only gets it when it took its place, as "Stop" does for
 *  "Start". Otherwise the page has it, since the next press would set off what nobody chose. */
function swap(box, ...parts) {
  const all = where => [...where.querySelectorAll('a[href], button, input, select, textarea, summary, [tabindex]')], rows = () => [...box.querySelectorAll('[data-row]')];
  const beside = row => row ? [...(row.matches('a[href], button') ? [row] : []), ...all(row)] : all(box).filter(x => !x.closest('[data-row]'));
  const says = x => x.tagName + (x.name || '') + x.textContent.replace(/[\d.,]+/g, '').trim();   // the number in it may be another one now
  const had = document.activeElement, inside = had !== box && box.contains(had), row = inside ? had.closest('[data-row]') : null;
  const line = rows().indexOf(row), kind = inside ? beside(row).filter(x => x.tagName === had.tagName) : [], words = inside && says(had);
  const which = kind.filter(x => says(x) === words).indexOf(had), place = kind.indexOf(had);
  box.replaceChildren(...parts.flat(9).filter(Boolean));
  if (!inside || document.activeElement === had) return;
  const now = rows(), here = row && (now.find(x => x.dataset.row === row.dataset.row) || now[Math.min(line, now.length - 1)]);
  const left = row && !here ? [] : beside(here).filter(x => x.tagName === had.tagName);
  ((box.contains(had) && had) || left.filter(x => says(x) === words)[which] || (had.hasAttribute('aria-expanded') && left.find(x => x.hasAttribute('aria-expanded'))) || (left.length === kind.length && left[place]) || page).focus({ preventScroll: true });
}
const bdi = text => h('bdi', {}, String(text));
/** How something stands, as a shape with a colour: ok, no, ask (needs somebody), odd (done, but look), wait, off, runs. `says`
 *  is for those who do not see it, where no words stand beside it. */
const SIGNS = { ok: 'check', no: 'cross', ask: 'heed', odd: 'odd' };
const sign = (kind, more = '', says = '') => h('span', { class: `mk ${kind} ${more}`.trim(), ...(says ? { role: 'img', 'aria-label': says, title: says } : { 'aria-hidden': 'true' }) }, SIGNS[kind] && icon(SIGNS[kind]));
/** A number with its unit beside it, so that down a list the digits stand under one another. `free`: it stands alone; `wide`: for units like MB/s. */
/** A percentage in a column: the sign small, on the side where the language has it. `less` stands before the number. */
const hundredth = (n, more = '', less = '') => h('span', { class: `q ${more}`.trim() }, new Intl.NumberFormat(place(), { style: 'percent' }).formatToParts(n / 100).filter(p => p.type !== 'literal').map(p => p.type === 'percentSign' ? h('i', {}, p.value) : h('span', {}, less + p.value)));
const amount = (value, unit, more = '') => h('span', { class: `q ${more}`.trim() }, h('span', {}, String(value)), h('i', {}, unit));
/** Where a download comes from. On a tracker that counts what is shared (`held`) nothing is stopped or deleted here. */
const tagged = (site, held, says) => h('span', { class: 'tag' + (held ? ' held' : ''), title: says }, held && icon('shield'), latin(site));
/** One of the programs, with its first letter: no signs or colours of others. */
const program = name => h('span', { class: 'prog', 'data-a': name[0].toUpperCase() }, latin(name));
/** A line that fills, from 0 to 100. Classes: stuck, done, waits. */
const filled = (part, more = '', says = '') => h('span', { class: `fill ${more}`.trim(), ...(says && { role: 'img', 'aria-label': says }) }, h('i', { css: { '--v': Math.max(0, Math.min(100, part)) } }));
/** The disk: how full it is, and from where on that is too much. */
const room = (used, limit) => h('span', { class: 'room' + (used >= limit ? ' over' : ''), css: { '--at': limit } }, h('i', { css: { '--v': used } }));
/** Rows that stand in for those that are still being read. */
const bones = (rows = 4) => h('ul', { class: 'bones', 'aria-hidden': 'true' }, Array.from({ length: rows }, (_, i) => h('li', {}, h('span', { class: 'p' }), h('div', {}, h('span', { class: 'bone', css: { '--v': [46, 34, 58, 40][i % 4] } }), h('span', { class: 'bone', css: { '--v': [30, 44, 26, 38][i % 4] } })), h('span', { class: 'bone' }))));
/** When there is nothing to do: that is good news, with a way on. */
const calm = (title, text, ...more) => h('div', { class: 'calm' }, h('h2', {}, sign('ok', 'large'), title), text && h('p', {}, text), more.length > 0 && h('div', { class: 'row' }, more));
/** A field to search with, and a list to choose from, each with its drawing. */
const seek = field => h('span', { class: 'seek' }, icon('search'), field);
const opens = list => h('span', { class: 'sel' }, list, icon('unfold'));
const out = (href, text) => h('a', { href, target: '_blank', rel: 'noopener noreferrer', title: t('opens_new') }, text);

/** The parts of the library: {name: the place of its page, its drawing, the program its titles come from}. */
const SECTIONS = { films: ['films', 'film', 'radarr'], series: ['series', 'series', 'sonarr'], music: ['music', 'music', 'lidarr'], other: ['videos', 'video', 'plex'] };
const shownSections = () => Object.keys(SECTIONS).filter(s => about.sections?.[s]);
const sectionPlace = (name, ...rest) => ['#', SECTIONS[name][0], ...rest].join('/');
/** The page of one film or one series, by the number that Radarr or Sonarr gives it, or by the name of its picture, "r12" or "s3". */
const titlePlace = (server, n, ...rest) => { const name = ['films', 'series'].find(s => SECTIONS[s][2] === server); return name && n ? sectionPlace(name, n, ...rest) : ''; };
const titleOf = art => /^[rs]\d+$/.test(art || '') ? titlePlace(art[0] === 'r' ? 'radarr' : 'sonarr', art.slice(1)) : '';
/** Something that leads to the page of its title, where it has one. */
const toTitle = (art, given, ...inside) => { const href = titleOf(art); return href ? h('a', { href, ...given }, inside) : h('span', given, inside); };
/** What a link is about besides its address: the page that it leads to begins with the downloads or findings of that site alone.
 *  It asks for that once, and whoever opens it later sees all of them. */
const linkWish = { site: '', section: '' };
const leadsWith = (site, section) => e => { if (!e.ctrlKey && !e.metaKey && !e.shiftKey) Object.assign(linkWish, { site, section }); };
const ledWith = () => { const now = { ...linkWish }; Object.assign(linkWish, { site: '', section: '' }); return now; };
/** Several things on one line. What is missing leaves no comma behind. */
const strung = list => list.filter(x => x || x === 0).flatMap((x, i) => i ? [t('comma'), x] : [x]);
/** One quiet line where something is left out since its section is switched off, with the way to switch it on. `apart`: on a
 *  page that would know nothing of the other videos in any case, as no program loads them and the disk does not tell them from the rest. */
function offLine(hidden, apart) {
  const names = (hidden || []).filter(s => !apart || s !== 'other').map(s => of('sections', s));
  return names.length > 0 && h('p', { class: 'hid' }, h('span', {}, sentence('sections_off', { names: listed(names) })), h('a', { class: 'link', href: '#/settings' }, t('settings')));
}

/** A sentence whose values keep their own direction. */
function sentence(key, values) {
  return t(key).split(/(\{\w+\})/).map(part => { const name = part.slice(1, -1); return part[0] === '{' && name in values ? bdi(values[name]) : part; });
}

class Wrong extends Error {}
let leaving = new AbortController();   // ends the questions of the page that is being left: the browser has only six ways to one address
const silent = h('p', { class: 'silent', role: 'status', hidden: true });   // stands above every page while the desk does not answer
page.before(silent);
function silence(on) {
  silent.textContent = of('errors', 'offline');
  silent.hidden = !on || !W.errors;
  if (!on) { clearInterval(silence.asks); silence.asks = 0; }
  else if (!silence.asks) silence.asks = setInterval(() => api('GET', 'health').catch(() => {}), 5000);   // not every page asks by itself
}
/** `lasts`: the answer is wanted also when the page is left, since it belongs to something somebody asked for. */
async function api(method, path, body, lasts) {
  let answer, data = {};
  try {
    const headers = { 'X-Desk-Session': session };
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    answer = await fetch('api/' + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), signal: method === 'GET' && !lasts && !/^(frame|work|health|words|session)\b/.test(path) ? leaving.signal : undefined });
    data = await answer.json();
    silence(false);
  } catch (error) {
    if (error.name === 'AbortError') throw Object.assign(new Wrong(''), { code: 'left' });
    silence(true);
    throw new Wrong(of('errors', 'offline'));
  }
  if (answer.ok) return data;
  if (answer.status === 401 && about.signed_in) { about.signed_in = false; show(); }
  throw Object.assign(new Wrong(because(data.error, data.detail)), { code: data.error, log: data.log });
}
const get = (path, values = {}, lasts) => api('GET', path + '?' + new URLSearchParams({ l: about.language, ...values }), undefined, lasts);
/** An order may change the numbers beside the pages, and one that failed is a new line of the log. Of many orders in a row one question is made. */
const post = (path, body = {}) => api('POST', path, body).finally(() => { clearTimeout(post.soon); post.soon = setTimeout(() => { if (about.signed_in) { counted = 0; count(); } }, 300); });
/** The desk takes only so many at once. */
const portions = (rows, most) => Array.from({ length: Math.ceil(rows.length / most) }, (_, i) => rows.slice(i * most, (i + 1) * most));

function tell(text, action, does) {
  if (!text) return;   // the answer to a page that was left
  clearTimeout(tell.timer);
  word.replaceChildren(h('div', {}, h('span', {}, text), action && h('button', { type: 'button', class: 'link', onclick: () => { word.replaceChildren(); page.focus({ preventScroll: true }); does(); } }, action)));
  tell.timer = setTimeout(() => word.replaceChildren(), action ? 8000 : 4000);
}

/** Says why something was not done, with the way to its line of the log where it has one. */
const sorry = error => error.log ? tell(error.message, t('log_why'), () => go(`#/log/deeds/${error.log}`)) : tell(error.message);

/** Runs what a button does. Until it is done the button turns a ring and takes no second press, and there is a sentence when
 *  it fails. It is not disabled, since a button that is disabled loses the focus. */
const atWork = new WeakSet();
const doing = (what, answer) => async event => {
  event.preventDefault();
  const button = event.submitter || event.currentTarget;
  if (atWork.has(button) || button.getAttribute('aria-disabled')) return;
  atWork.add(button);
  button.setAttribute('aria-busy', 'true');
  if (answer) { answer.className = 'answer'; answer.textContent = ''; }
  try { await what(); }
  catch (error) {
    if (!(error instanceof Wrong)) throw error;
    if (error.code === 'left') return;
    if (answer) { answer.className = 'answer bad'; answer.textContent = error.message; } else sorry(error);
  } finally { atWork.delete(button); button.removeAttribute('aria-busy'); }
};
const button = (text, what, given = {}) => h('button', { type: 'button', class: 'btn', onclick: doing(what), ...given }, text);

/** A question before something is done. `away`: what is agreed to takes something away. */
function ask(text, yes, typed, away) {
  const turning = [...document.querySelectorAll('[aria-busy]')];   // nothing is done as long as the question stands
  turning.forEach(b => b.removeAttribute('aria-busy'));
  return new Promise(done => {
    const field = typed && h('input', { class: 'inp ltr', autocomplete: 'off', 'aria-label': typed });
    const box = h('dialog', {}, h('form', { method: 'dialog', onsubmit: e => { e.preventDefault(); if (!typed || field.value.trim() === typed) box.close('yes'); } }, h('p', {}, text), field,
      h('div', { class: 'row' }, h('button', { class: 'btn ' + (away ? 'away' : 'go') }, yes), h('button', { type: 'button', class: 'btn quiet', autofocus: Boolean(away) && !typed, onclick: () => box.close('') }, t('cancel')))));   // where something is lost, a key pressed in haste loses nothing
    box.addEventListener('close', () => { box.remove(); turning.filter(b => atWork.has(b)).forEach(b => b.setAttribute('aria-busy', 'true')); done(box.returnValue === 'yes'); });
    document.body.append(box);
    box.showModal();
  });
}

// ---- times

/** The language with its country or script, where two letters do not say which one is written here. */
const TAGS = { pt: 'pt-BR', zh: 'zh-Hans' };
const place = () => about.language === 'ar' ? 'ar-AE-u-nu-latn-ca-gregory' : TAGS[about.language] || about.language;
/** The days by their numbers, 0 is Sunday, from the one with which a week begins where this language is spoken. */
function weekFrom() {
  const where = new Intl.Locale(place()), first = (where.getWeekInfo?.() || where.weekInfo || { firstDay: 1 }).firstDay;
  return [0, 1, 2, 3, 4, 5, 6].map(i => (i + first) % 7);
}
const clock = at => new Date(at * 1000).toLocaleTimeString(place(), { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
/** A day in words: today, one of this week by its name, or its date. */
function daySaid(at) {
  const day = new Date(at * 1000), back = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(at * 1000).setHours(0, 0, 0, 0)) / 864e5);
  return back === 0 ? t('today') : back === 1 ? t('yesterday') : back === -1 ? t('tomorrow')
    : day.toLocaleDateString(place(), back > 0 && back < 7 ? { weekday: 'long' } : { day: 'numeric', month: 'long', ...(Math.abs(back) > 300 && { year: 'numeric' }) });
}
const moment = at => t('at', { day: daySaid(at), time: clock(at) });
function length(seconds) {
  if (seconds < 90) return t('seconds', { count: Math.round(seconds) });
  const minutes = Math.round(seconds / 60);
  return minutes < 90 ? t('minutes', { count: minutes }) : t('hours', { hours: Math.floor(minutes / 60), minutes: minutes % 60 });
}
const next = n => t('at', { day: n.day === 0 ? t('today') : n.day === 1 ? t('tomorrow') : of('weekdays', n.weekday), time: n.time });
const TONE = { running: 'live', starting: 'live', waiting: 'live', finished: 'good', up: 'good', failed: 'bad', unfinished: 'bad', lost: 'bad', down: 'bad', look: 'warn', missed: 'warn', skipped: 'warn', setup: 'warn', unreadable: 'warn', unread: 'warn', warnings: 'soft' };
const state = s => h('span', { class: 'state ' + (TONE[s] || 'soft') }, of('states', s));
/** Numbers as the language writes them, 8,500 or 8.500: one alone, one with a fixed count of digits after its point, and a part of a hundred. */
const number = n => typeof n === 'number' ? n.toLocaleString(place()) : n;
const digits = (n, after) => n.toLocaleString(place(), { minimumFractionDigits: after, maximumFractionDigits: after });
const percent = n => (n / 100).toLocaleString(place(), { style: 'percent', maximumFractionDigits: 1 });

// ---- sizes, pictures and names

const GB = 2 ** 30, TB = 2 ** 40;
/** As DSM and Radarr count: 1 GB is 1024 MB. */
const measured = n => n >= TB * 0.995 ? [digits(n / TB, n < 10 * TB ? 2 : 1), of('sizes', 'TB')] : n >= GB ? [digits(n / GB, n < 100 * GB ? 1 : 0), of('sizes', 'GB')] : n >= 2 ** 20 || !n ? [number(Math.round(n / 2 ** 20)), of('sizes', 'MB')] : [number(Math.ceil(n / 1024)), of('sizes', 'KB')];
const paced = n => n >= 2 ** 20 ? [digits(n / 2 ** 20, 1), of('sizes', 'MB/s')] : [number(Math.round(n / 1024)), of('sizes', 'KB/s')];
/** The same in a sentence, and in a column (see `amount`). */
const size = n => bdi(measured(n).join(' '));
const sized = (n, more) => amount(...measured(n), more);
const speed = n => bdi(paced(n).join(' '));
const speeding = (n, more = '') => amount(...paced(n), `wide ${more}`);
const latin = text => h('bdi', { dir: 'ltr' }, String(text));
const picture = (art, kind) => `art/${about.art}/${art}/${kind}`;
/** A poster. When there is none its place stays, with the title in it. */
function poster(art, title = '') {
  const empty = () => h('span', { class: 'p none', dir: 'auto' }, title);
  return art ? h('img', { class: 'p', src: picture(art, 'poster'), alt: title, loading: 'lazy', onerror: e => e.target.replaceWith(empty()) }) : empty();
}
const wide = (art, kind = 'fan') => art && h('img', { class: 'art', src: picture(art, kind), alt: '', onerror: e => e.target.remove() });
const listed = names => new Intl.ListFormat(place(), { type: 'conjunction' }).format(names);
const genres = list => listed((list || []).map(g => of('genres', g)));

const TONGUES = { 'Portuguese (Brazil)': 'pt-BR', 'Spanish (Latino)': 'es-419', Flemish: 'nl-BE', Tagalog: 'tl' };
/** Radarr names a language in English; the page says it in its own. */
function tongue(name) {
  if (!TONGUES.English) for (const code of 'ar bg bn bs ca cs da de el en es et fa fi fr he hi hr hu id is it ja ka kn ko lt lv mk ml mr ms nl no pl pt ro ru sk sl sq sr sv ta te th tl tr uk ur vi yue nan zh'.split(' ')) TONGUES[new Intl.DisplayNames('en', { type: 'language' }).of(code)] = code;
  return TONGUES[name] ? new Intl.DisplayNames(place(), { type: 'language' }).of(TONGUES[name]) : name;
}
/** As a word that stands alone, and not inside a sentence. */
const capital = text => text.charAt(0).toLocaleUpperCase(place()) + text.slice(1);
/** How long until something is there, in words. */
function ahead(seconds) {
  const minutes = Math.round(seconds / 60), hours = Math.round(minutes / 60);
  return minutes < 2 ? t('in_a_moment') : new Intl.RelativeTimeFormat(place()).format(...(minutes < 60 ? [minutes, 'minute'] : hours < 48 ? [hours, 'hour'] : [Math.round(hours / 24), 'day']));
}

// ---- one page after the other

/** How the page that is open reads itself anew in its place, with what is open, chosen and scrolled to on it. A page that
 *  has nothing of the kind stays as it is until it is opened again. */
let renews = { turn: 0, look: null };
const renewing = (mine, look) => { if (mine === turn) renews = { turn: mine, look }; };
const renew = async () => { if (renews.turn === turn && renews.look) await renews.look(); };

/** Whether somebody has a list open to choose from: it would close with the page under it drawn anew. */
const choosing = () => { try { return !!document.querySelector('select:open'); } catch { return false; } };   // not every browser can say
/** Repeats a look at the desk for as long as this page is the one shown and somebody can see it. */
function every(seconds, mine, look) {
  if (mine !== turn) return;   // another page was opened meanwhile, and the timer is its own
  clearTimeout(timer);
  timer = setTimeout(async () => {
    if (mine !== turn) return;
    if (!document.hidden && !choosing()) { try { await look(); } catch (error) { if (!(error instanceof Wrong)) throw error; } }
    if (mine !== turn) return;
    if (!document.hidden) count();   // the numbers beside the pages follow as well
    every(seconds, mine, look);
  }, seconds * 1000);
}

