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

// The frame around the pages, the way from one to the other, and the door.

const NAV = [['', 'home', 'home'], ['fix', 'fix', 'fix'], ['sagas', 'sagas', 'saga'], ['down', 'down', 'down'], ['tonight', 'tonight', 'moon'], null, ['torrents', 'torrents', 'flow'], ['apps', 'apps', 'apps'], ['space', 'space', 'disk'], ['tools', 'tools', 'tools'], ['log', 'log', 'log'], ['settings', 'settings', 'gear']];
const PAGES = { '': homePage, fix: fixPage, sagas: sagasPage, down: downPage, torrents: torrentsPage, apps: appsPage, app: appPage, tonight: tonightPage, space: spacePage, tools: toolsPage, tool: toolPage, add: addPage, log: logPage, settings: settingsPage };
const LIBRARY = ['', 'fix', 'sagas', 'down', 'tonight', 'space'];   // pressed once more, they are read anew

function go(where) { if (location.hash === where) show(); else location.hash = where; }

let counts = {}, counted = 0;
function frame(name) {
  document.body.classList.toggle('out', !about.signed_in);
  if (!about.signed_in) { side.replaceChildren(); return; }
  const here = { tool: 'tools', add: 'tools', app: 'apps' }[name] || name, disk = counts.disk, used = disk && 100 * (1 - disk.free / disk.total);
  swap(side, h('a', { class: 'brand', href: '#/' }, h('img', { src: 'icon.svg', alt: '' }), t('name')),
    h('nav', { 'aria-label': t('name') }, NAV.map(n => n ? h('a', { href: '#/' + (n[0] === 'log' && counts.log > 0 ? 'log/faults' : n[0]), onclick: () => { if (location.hash === '#/' + n[0] && LIBRARY.includes(n[0])) show(true); }, class: ['torrents', 'apps', 'space', 'log', 'settings'].includes(n[0]) ? 'more' : '', 'aria-current': n[0] === here && 'page' }, icon(n[2]), h('span', {}, t(n[1])), counts[n[0]] > 0 && h('b', { class: 'n' }, number(counts[n[0]]))) : h('hr'))),
    disk && h('a', { class: 'disk', href: '#/space' }, phrase('disk_left', { free: h('span', { class: 'n' }, size(disk.free)), all: h('span', { class: 'n' }, size(disk.total)) }), h('div', { class: 'bar' }, h('i', { class: used >= counts.limit ? 'qs' : 'q4', css: { width: used + '%' } })), h('span', { class: 'faint' }, t('disk_limit', { limit: counts.limit + '%' }))));
}
/** The numbers beside the pages. They are asked for with each page, but not more often than every few seconds. */
async function count(name) {
  if (Date.now() - counted < 8000) return;
  counted = Date.now();
  try { counts = await get('frame'); if (about.signed_in) frame(location.hash.split('/')[1] || ''); } catch (error) { if (!(error instanceof Wrong)) throw error; }
}

async function show(anew) {
  const mine = ++turn;
  clearTimeout(timer);
  const [, name = '', ...rest] = location.hash.split('/');
  frame(name);
  document.title = t('name');
  if (!about.signed_in) { page.replaceChildren(about.set_up ? login() : setup()); return; }
  const slow = anew !== true && setTimeout(() => { if (mine === turn && shown !== mine) page.replaceChildren(h('div', { class: 'wrap' }, h('p', { class: 'dim empty' }, t('loading')))); }, 250);
  if (anew === true) counted = 0;
  count(name);
  try { await (PAGES[name] || homePage)(mine, ...rest.map(decodeURIComponent)); }
  catch (error) {
    if (!(error instanceof Wrong)) throw error;
    if (mine === turn && about.signed_in) page.replaceChildren(h('div', { class: 'wrap' }, h('p', { class: 'bad empty' }, error.message), button(t('retry'), show)));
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

// ---- the password

const password = (label, name) => h('label', {}, h('b', {}, label), h('input', { type: 'password', class: 'inp', name, required: true, autocomplete: name === 'old' || name === 'now' ? 'current-password' : 'new-password' }));

function enter(answer) {
  session = answer.session;
  about.art = answer.art;
  localStorage.setItem('desk-session', session);
  about.signed_in = about.set_up = true;
}
const door = (...inside) => h('div', { class: 'door' }, h('div', { class: 'brand' }, h('img', { src: 'icon.svg', alt: '' }), t('name')), inside);

function setup() {
  const said = h('p', { class: 'answer', role: 'alert' });
  const choice = h('select', { class: 'inp', onchange: async e => { await speak(e.target.value); localStorage.setItem('desk-language', about.language); show(); } }, Object.entries(about.languages).map(([id, name]) => h('option', { value: id, selected: id === about.language }, name)));
  return door(h('form', { class: 'form', onsubmit: doing(async () => {
    const form = page.querySelector('form').elements;
    if (form.first.value !== form.second.value) throw new Wrong(t('password_differs'));
    enter(await post('setup', { password: form.first.value, language: about.language }));
    go('#/');
  }, said) }, h('h1', {}, t('setup_title')), h('p', { class: 'dim' }, t('setup_text')), h('label', {}, h('b', {}, t('language')), choice), password(t('password'), 'first'), password(t('password_again'), 'second'), said, h('div', { class: 'row' }, h('button', { class: 'btn go' }, t('start')))));
}

function login() {
  const said = h('p', { class: 'answer', role: 'alert' });
  return door(h('form', { class: 'form', onsubmit: doing(async () => { enter(await post('login', { password: page.querySelector('form').elements.now.value })); show(); }, said) },
    h('h1', {}, t('login_title')), password(t('password'), 'now'), said, h('div', { class: 'row' }, h('button', { class: 'btn go' }, t('login'))), h('p', { class: 'sm dim' }, t('forgot'))));
}

window.addEventListener('hashchange', () => { if (fixPage.goes(...location.hash.split('/').slice(1))) return; show(); page.focus({ preventScroll: true }); window.scrollTo(0, 0); });
/** What goes wrong in the page itself is written down as well, a few times at most: otherwise only the browser would know. */
let odd = 0;
const wrote = (words, where) => { if (about.signed_in && ++odd < 6) post('page-fault', { words: String(words), place: String(where) }).catch(() => {}); };
window.addEventListener('error', e => (e.filename || '').startsWith(location.origin + '/') && !e.message.startsWith('ResizeObserver loop') && wrote(e.message, `${(e.filename || '').split('/').pop()}:${e.lineno} ${location.hash}`));
window.addEventListener('unhandledrejection', e => { if (!(e.reason instanceof Wrong) && !(e.reason?.stack || '').includes('-extension://')) wrote(e.reason?.message || e.reason, `${(e.reason?.stack || '').split('\n')[1]?.trim().replace(/https?:\/\/[^/]+\//, '') || ''} ${location.hash}`); });
begin().catch(() => page.replaceChildren(h('p', { class: 'bad empty' }, 'Library Desk does not answer. Reload the page to try again.')));
