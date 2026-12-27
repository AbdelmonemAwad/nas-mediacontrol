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

const page = document.getElementById('page'), side = document.getElementById('side'), word = document.getElementById('word');
let W = {}, about = {}, session = localStorage.getItem('desk-session') || '', turn = 0, timer = 0;

// ---- small tools

const t = (key, values = {}) => (typeof W[key] === 'string' ? W[key] : key).replace(/\{(\w+)\}/g, (all, name) => name in values ? values[name] : all);
const of = (group, key) => (W[group] || {})[key] ?? key;   // some words are empty on purpose
/** Why something was not done. A reason can come from a check beforehand or from the work itself, and both have their words. */
const because = (code, detail = '', first = 'errors', then = 'cannot') => (of(first, code) === code ? of(then, code) : of(first, code)).replace('{detail}', detail || '');
/** A number with its noun: Arabic has six forms of it, English two. */
function many(what, count) {
  const forms = (W.counted || {})[what] || {}, rule = new Intl.PluralRules(about.language || 'en').select(count);
  return (forms[rule] || forms.other || '{count}').replace('{count}', number(count));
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
  pause: 'M8.5 6v12M15.5 6v12',
  plus: 'M12 5v14M5 12h14',
  flow: 'M7.5 4v13m-3.5-3.5L7.5 17l3.5-3.5M16.5 20V7M13 10.5 16.5 7l3.5 3.5',
  log: 'M6 3.5h9l3.5 3.5v13.5H6zM9.5 9.5h5M9.5 13h5.5M9.5 16.5h3.5',
  more: 'm7 10 5 5 5-5',
  apps: 'M12 3.5 19.5 8v8L12 20.5 4.5 16V8zM4.5 8l7.5 4.2L19.5 8M12 12.2v8.3',
  slow: 'M5 17a7.5 7.5 0 1 1 14 0M12 13.5 9 9.5M4 20h16',
  falls: 'M7 5v14m-3.5-3.5L7 19l3.5-3.5M13 7h7M13 12h5M13 17h3',
  rises: 'M7 19V5M3.5 8.5 7 5l3.5 3.5M13 7h3M13 12h5M13 17h7'
};
const drawn = (tag, given) => { const e = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const [k, v] of Object.entries(given)) e.setAttribute(k, v); return e; };
function icon(name) {
  const box = drawn('svg', { viewBox: '0 0 24 24', class: 'i', 'aria-hidden': 'true' });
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
const out = (href, text) => h('a', { href, target: '_blank', rel: 'noopener noreferrer', title: t('opens_new') }, text);

/** A sentence whose values keep their own direction. */
function sentence(key, values) {
  return t(key).split(/(\{\w+\})/).map(part => { const name = part.slice(1, -1); return part[0] === '{' && name in values ? bdi(values[name]) : part; });
}

class Wrong extends Error {}
const silent = h('p', { class: 'silent', role: 'status', hidden: true });   // stands above every page while the desk does not answer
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
  throw Object.assign(new Wrong(because(data.error, data.detail)), { code: data.error, log: data.log });
}
const get = (path, values = {}) => api('GET', path + '?' + new URLSearchParams({ l: about.language, ...values }));
const post = (path, body = {}) => api('POST', path, body);
/** The desk takes only so many at once. */
const portions = (rows, most) => Array.from({ length: Math.ceil(rows.length / most) }, (_, i) => rows.slice(i * most, (i + 1) * most));

function tell(text, action, does) {
  clearTimeout(tell.timer);
  word.replaceChildren(h('div', {}, h('span', {}, text), action && h('button', { type: 'button', class: 'link', onclick: () => { word.replaceChildren(); does(); } }, action)));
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
    if (answer) { answer.className = 'answer bad'; answer.textContent = error.message; } else if (error.log) tell(error.message, t('log_why'), () => go(`#/log/deeds/${error.log}`)); else tell(error.message);
  } finally { button.removeAttribute('aria-disabled'); }
};
const button = (text, what, given = {}) => h('button', { type: 'button', class: 'btn', onclick: doing(what), ...given }, text);

function ask(text, yes, typed) {
  return new Promise(done => {
    const field = typed && h('input', { class: 'inp ltr', autocomplete: 'off', 'aria-label': typed });
    const box = h('dialog', {}, h('form', { method: 'dialog', onsubmit: e => { e.preventDefault(); if (!typed || field.value.trim() === typed) box.close('yes'); } }, h('p', {}, text), field,
      h('div', { class: 'row' }, h('button', { class: 'btn go' }, yes), h('button', { type: 'button', class: 'btn', onclick: () => box.close('') }, t('cancel')))));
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

// ---- sizes, pictures and names

const GB = 2 ** 30, TB = 2 ** 40;
/** As DSM and Radarr count: 1 GB is 1024 MB. */
const size = n => bdi(n >= TB * 0.995 ? `${(n / TB).toFixed(n < 10 * TB ? 2 : 1)} TB` : n >= GB ? `${(n / GB).toFixed(n < 100 * GB ? 1 : 0)} GB` : n >= 2 ** 20 || !n ? `${Math.round(n / 2 ** 20)} MB` : `${Math.ceil(n / 1024)} KB`);
const latin = text => h('bdi', { dir: 'ltr' }, String(text));
const picture = (art, kind) => `art/${about.art}/${art}/${kind}`;
/** A poster. When there is none its place stays, with the title in it. */
function poster(art, title = '') {
  const empty = () => h('span', { class: 'p none', dir: 'auto' }, title);
  return art ? h('img', { class: 'p', src: picture(art, 'poster'), alt: title, loading: 'lazy', onerror: e => e.target.replaceWith(empty()) }) : empty();
}
const wide = (art, kind = 'fan') => art && h('img', { class: 'art', src: picture(art, kind), alt: '', onerror: e => e.target.remove() });
const genres = list => (list || []).map(g => of('genres', g)).join(t('and'));

const TONGUES = {};
/** Radarr names a language in English; the page says it in its own. */
function tongue(name) {
  if (!TONGUES.English) for (const code of 'ar bg bn bs ca cs da de el en es et fa fi fr he hi hr hu id is it ja ka kn ko lt lv mk ml mr ms nl no pl pt ro ru sk sl sq sr sv ta te th tl tr uk ur vi zh'.split(' ')) TONGUES[new Intl.DisplayNames('en', { type: 'language' }).of(code)] = code;
  return TONGUES[name] ? new Intl.DisplayNames(about.language, { type: 'language' }).of(TONGUES[name]) : name;
}
/** How long until something is there, in words. */
function ahead(seconds) {
  const minutes = Math.round(seconds / 60), hours = Math.round(minutes / 60);
  return minutes < 2 ? t('in_a_moment') : t('in_time', { time: minutes < 60 ? many('minutes_ahead', minutes) : hours < 48 ? many('hours', hours) : many('days', Math.round(hours / 24)) });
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
    if (mine === turn) every(seconds, mine, look);
  }, seconds * 1000);
}

