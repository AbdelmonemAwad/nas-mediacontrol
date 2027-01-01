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

// The frame around the pages, the way from one to the other, and the door.

/** The pages in their groups, each with its place, its name, its drawing and a shorter name for the bar of a phone where it needs one. A section of the library has one while it is switched on. */
const NAV = () => [[['', t('home'), 'home']], shownSections().map(s => [SECTIONS[s][0], of('sections', s), SECTIONS[s][1], W.sections_short[s]]), [['down', t('down'), 'down'], ['torrents', t('torrents'), 'flow'], ['space', t('space'), 'disk'], ['sources', t('origins'), 'tag'], ['security', t('security'), 'watch']],
  [['apps', t('apps'), 'apps'], ['tools', t('tools'), 'tools'], ['log', t('log'), 'log'], ['settings', t('settings'), 'gear']]].filter(group => group.length);
const PAGES = { '': homePage, ...Object.fromEntries(Object.entries(SECTIONS).map(([name, [where]]) => [where, (mine, ...rest) => sectionPage(mine, name, ...rest)])), down: (mine, where) => downPage(mine, Object.keys(SECTIONS).find(s => SECTIONS[s][0] === where && PARTS[s].includes('down')) || '', true),
  torrents: torrentsPage, security: securityPage, apps: appsPage, app: appPage, space: spacePage, bin: binPage, sources: sourcesPage, tools: toolsPage, tool: toolPage, add: addPage, log: logPage, settings: settingsPage, more: morePage };
/** What the bar of a phone has a place for, beside the way to all the rest: three sections at most. */
const barred = () => ['', ...shownSections().slice(0, 3).map(s => SECTIONS[s][0]), 'down'];
const LIBRARY = ['', ...Object.values(SECTIONS).map(s => s[0]), 'down', 'space', 'sources', 'security'];   // pressed once more, they are read anew

/** Where a page stands now that was one of its own before the library had sections, or "". A repair belongs to the section that
 *  its name tells of, and one that tells of none to the first that has repairs. */
function moved([name = '', ...rest]) {
  if (name === 'sagas' || name === 'tonight') return sectionPlace('films', name, ...rest);
  if (name !== 'fix') return '';
  const [tab, key = ''] = rest, group = key.split('.')[1];
  return sectionPlace(tab === 'poor' || /^film/.test(group) ? 'films' : ['files', 'gaps'].includes(group) ? 'series' : shownSections().find(s => PARTS[s].includes('fix')) || 'films', name, ...rest);
}

function go(where) { if (location.hash === where) show(); else location.hash = where; }

let counts = {}, counted = 0, countsCome = null;
function frame(name) {
  document.body.classList.toggle('out', !about.signed_in);
  if (!about.signed_in) { side.replaceChildren(); return; }
  const here = { tool: 'tools', add: 'tools', app: 'apps', bin: 'space' }[name] || name, groups = NAV(), bar = barred();
  const parts = [h('a', { class: 'brand', href: '#/' }, h('img', { src: 'icon.svg', alt: '' }), t('name')),
    h('nav', { 'aria-label': t('name'), css: { '--n': bar.length + 1 } }, groups.map((group, i) => [i > 0 && h('hr'), group.map(([to, text, mark, short]) => h('a', { href: leads(to), onclick: () => { if (location.hash === '#/' + to && LIBRARY.includes(to)) show(true); }, class: bar.includes(to) ? '' : 'more', 'aria-current': to === here && 'page' }, icon(mark), short ? [h('span', { class: 'in-full' }, text), h('span', { class: 'in-short' }, short)] : h('span', {}, text), tally(to)))]),
      h('a', { href: '#/more', class: 'phone', 'aria-current': (here === 'more' || !bar.includes(here) && groups.flat().some(([to]) => to === here)) && 'page' }, icon('more'), h('span', {}, t('more_pages')), tallyMore())),
    diskLine()].filter(Boolean);
  if (parts.length !== side.childNodes.length || parts.some((part, i) => !part.isEqualNode(side.childNodes[i]))) swap(side, parts);   // a link that is made anew while it is being pressed would not lead anywhere
  sectionTell();
}
/** An error that is still going on and a file that may do harm are the only numbers that are not simply how many there are. That of a section is what there is to replace in it. */
const leads = name => '#/' + (name === 'log' && counts.log > 0 ? 'log/faults' : name);
const tally = name => {
  const fixes = name in { films: 0, series: 0 } && counts.fix_of?.[name], count = fixes || (name === 'security' ? counts.threats : ['down', 'log'].includes(name) && counts[name]), wrong = { log: 'log_going_on', security: 'threat_number' }[name];
  return count > 0 && h('b', wrong ? { class: 'wrong', title: t(wrong) } : fixes ? { title: t('open_count', { count: number(count) }) } : {}, number(count));
};
/** On a phone both of these stand behind the way to the rest, so their number is there. */
const tallyMore = () => { const log = counts.log || 0, threats = counts.threats || 0; return log + threats > 0 && h('b', { class: 'wrong', title: [log > 0 && t('log_going_on'), threats > 0 && t('threat_number')].filter(Boolean).join(t('comma')) }, number(log + threats)); };
/** What is left on the disk, and how much of it until the point from which on it is too full. */
function diskLine() {
  const disk = counts.disk;
  if (!disk) return '';
  const used = 100 * (1 - disk.free / disk.total), left = disk.free - disk.total * (1 - counts.limit / 100);
  return h('a', { class: 'disk', href: '#/space' }, phrase('disk_left', { free: h('strong', {}, sized(disk.free, 'free')), all: size(disk.total) }), room(used, counts.limit), h('span', { class: left < 0 ? 'warn' : 'faint' }, sentence(left < 0 ? 'disk_over' : 'disk_until', { size: measured(Math.abs(left)).join(' '), limit: percent(counts.limit) })));
}
async function morePage(mine) {
  const draw = () => put(mine, h('div', { class: 'wrap' }, heading(t('more_pages')), h('nav', { class: 'rest', 'aria-label': t('more_pages') }, NAV().flat().filter(([to]) => !barred().includes(to)).map(([to, text, mark]) => h('a', { href: leads(to) }, icon(mark), h('span', {}, text), tally(to), icon('fwd')))), diskLine()));
  draw();
  await countsCome?.catch(() => {});   // the numbers and the disk come a moment later
  draw();
  every(20, mine, async () => { await count(); draw(); });
}
/** The section that the open page is about, or "". */
const openSection = () => { const [, name, part] = location.hash.split('/'); return Object.keys(SECTIONS).find(s => SECTIONS[s][0] === (name === 'down' ? part : name)) || ''; };
/** The numbers beside the pages. They are asked for with each page, but not more often than every few seconds. */
async function count(name) {
  if (Date.now() - counted < 8000) return;
  counted = Date.now();
  try {
    counts = await (countsCome = get('frame'));
    if (!about.signed_in) return;
    if (JSON.stringify(counts.sections) !== JSON.stringify(about.sections)) {
      const open = openSection(), was = about.sections[open];
      await switched();
      if (open && open === openSection() && was !== about.sections[open]) { show(); return; }   // nothing of it stands there any longer, or all of it is there again
    }
    frame(location.hash.split('/')[1] || '');
  } catch (error) { if (!(error instanceof Wrong)) throw error; }
}

/** A question belongs to the page it was asked on. It stays when that page is only made anew. */
const shut = () => document.querySelectorAll('dialog[open]').forEach(d => d.close(''));
async function show(anew) {
  const mine = ++turn;
  leaving.abort(); leaving = new AbortController();
  if (anew !== true || !about.signed_in) shut();
  clearTimeout(timer);
  const now = moved(location.hash.split('/').slice(1));
  if (now && about.signed_in) history.replaceState(null, '', now);
  const [, name = '', ...rest] = location.hash.split('/');
  frame(name);
  document.title = t('name');
  if (!about.signed_in) { page.replaceChildren(about.set_up ? login() : setup()); return; }
  const slow = anew !== true && setTimeout(() => { if (mine === turn && shown !== mine) page.replaceChildren(h('div', { class: 'wrap between' }, h('p', { class: 'vh', role: 'status' }, t('loading')), bones(6))); }, 250);
  if (anew === true) counted = 0;
  count(name);
  try { await (PAGES[name] || homePage)(mine, ...rest.map(decodeURIComponent)); }
  catch (error) {
    if (!(error instanceof Wrong)) throw error;
    if (mine === turn && about.signed_in) page.replaceChildren(h('div', { class: 'wrap between' }, h('div', { class: 'calm' }, h('h2', {}, sign('no', 'large'), error.message), h('div', { class: 'row' }, button([icon('again'), t('retry')], show)))));
    if (!error.code) every(5, mine, async () => { await api('GET', 'health'); show(); });   // no answer at all: the page comes by itself once there is one
  } finally { clearTimeout(slow); }
}
let shown = 0;   // the turn whose page stands there: it may still be waiting for its last piece
const put = (mine, ...parts) => { if (mine === turn) { shown = mine; swap(page, ...parts); } };

async function speak(language) {
  W = await api('GET', 'words/' + language);
  about.language = language;
  document.documentElement.lang = TAGS[language] || language;
  document.documentElement.dir = t('dir');
}

async function begin() {
  about = await api('GET', 'session');
  let language = localStorage.getItem('desk-language');
  if (!about.languages[language]) language = about.set_up ? about.language : navigator.languages.map(l => l.split('-')[0].toLowerCase()).find(l => about.languages[l]) || 'en';
  await speak(language);
  show();
}

// ---- the password

const password = (label, name) => h('label', {}, h('b', {}, label), h('input', { type: 'password', class: 'inp', name, required: true, autocomplete: name === 'old' || name === 'now' ? 'current-password' : 'new-password' }));

function enter(answer) {
  session = answer.session;
  Object.assign(about, { art: answer.art, sections: answer.sections });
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
  }, said) }, h('h1', {}, t('setup_title')), h('p', { class: 'dim' }, t('setup_text')), h('label', {}, h('b', {}, t('language')), opens(choice)), password(t('password'), 'first'), password(t('password_again'), 'second'), said, h('div', { class: 'row' }, h('button', { class: 'btn go' }, t('start')))));
}

function login() {
  const said = h('p', { class: 'answer', role: 'alert' });
  return door(h('form', { class: 'form', onsubmit: doing(async () => { enter(await post('login', { password: page.querySelector('form').elements.now.value })); show(); }, said) },
    h('h1', {}, t('login_title')), password(t('password'), 'now'), said, h('div', { class: 'row' }, h('button', { class: 'btn go' }, t('login'))), h('p', { class: 'sm dim' }, t('forgot'))));
}

/** The address that was open before this one. */
let leftPlace = '';
// Before the words are there nothing can be shown; begin() then opens the page that is asked for by that time.
window.addEventListener('hashchange', e => { if (!W.errors) return; leftPlace = new URL(e.oldURL).hash; shut(); if ([fixPage, copiesPage, titlePage].some(p => p.goes(...location.hash.split('/').slice(1)))) return; show(); page.focus({ preventScroll: true }); window.scrollTo(0, 0); });
/** What goes wrong in the page itself is written down as well, a few times at most: otherwise only the browser would know. */
let odd = 0;
const wrote = (words, where) => { if (about.signed_in && ++odd < 6) post('page-fault', { words: String(words), place: String(where) }).catch(() => {}); };
window.addEventListener('error', e => (e.filename || '').startsWith(location.origin + '/') && !e.message.startsWith('ResizeObserver loop') && wrote(e.message, `${(e.filename || '').split('/').pop()}:${e.lineno} ${location.hash}`));
window.addEventListener('unhandledrejection', e => { if (!(e.reason instanceof Wrong) && !(e.reason?.stack || '').includes('-extension://')) wrote(e.reason?.message || e.reason, `${(e.reason?.stack || '').split('\n')[1]?.trim().replace(/https?:\/\/[^/]+\//, '') || ''} ${location.hash}`); });
const wake = () => begin().catch(() => { setTimeout(wake, 5000); });
wake();
