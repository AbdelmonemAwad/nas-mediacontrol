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

// The pages about the library: the plan of the day, the repairs, the series of films, the downloads, an evening, the space.

const heading = (title, text, ...more) => h('div', { class: 'head' }, h('div', {}, h('h1', {}, title), text && h('p', {}, text)), more);
const label = (art, title, sub, more = {}) => h('div', { class: 'film', ...more }, poster(art, title), h('b', { dir: 'auto' }, title), sub && h('span', { class: 'xs faint' }, sub));
const titled = server => server[0].toUpperCase() + server.slice(1);
const mark = name => h('span', { class: 'got' }, icon(name));

/** What stands above a page of the library: that it is being read, or that a server is silent. */
function notice(data) {
  const lines = [data.reading && [t(data.taken ? 'reading_again' : 'reading_first')], !data.reading && data.said && !data.taken && [t('reading_failed'), ' ', latin(data.said)],
    ...Object.entries(data.silent).map(([s, code]) => { const name = s[0].toUpperCase() + s.slice(1); return [code === 'key_refused' ? of('errors', code).replace('{detail}', name) : t('server_quiet', { name })]; })].filter(Boolean);
  return lines.map(l => h('p', { class: 'notice' }, l));
}

/** Follows what was asked of a server until its end, whatever page is open meanwhile, and says how it ended. */
const followed = new Set();
async function follow(numbers) {
  numbers.forEach(n => followed.add(n));
  if (follow.runs) return;
  follow.runs = true;
  const ends = [];
  while (followed.size) {
    await new Promise(done => setTimeout(done, 2000));
    let data;
    try { data = await get('work'); } catch { continue; }
    const before = ends.length;
    for (const n of [...followed]) {
      const job = data.work.find(w => w.id === n);
      if (job && job.state === 'runs') continue;
      followed.delete(n);
      if (job) ends.push(job);
    }
    const bad = ends.filter(job => job.state !== 'done').length;
    if (ends.length > before) tell(followed.size ? t('work_goes', { done: number(ends.length), all: number(ends.length + followed.size) }) : ends.length === 1 ? ended(ends[0]) : t(bad ? 'work_mixed' : 'work_done', { done: number(ends.length - bad), bad: number(bad) }));
    if (ends.length > before) { try { await renew(); counted = 0; count(); } catch (error) { if (!(error instanceof Wrong)) throw error; } }
  }
  follow.runs = false;
}
const ended = job => t(`${job.what}_${job.state}`, { title: `\u2068${job.title}\u2069`, why: job.code ? of('errors', job.code).replace('{detail}', job.detail || '') : '' });

/** What has to be known before a file makes room for another one: the name of the new one, and in what it may be less. */
const beware = (r, language) => [h('span', { class: 'name sm dim', dir: 'ltr' }, r.release), r.doubt ? t('bring_doubt') + ' ' : '', r.has && !r.better && r.has !== r.sharp ? t('bring_less', { has: r.has, sharp: r.sharp }) + ' ' : '', foreign(r, language), ' '];
const foreign = (r, language) => !language || r.languages.includes(language) ? '' : r.languages.length ? t('bring_tongue', { spoken: r.languages.map(tongue).join(t('and')), language: tongue(language) }) : t('bring_unsaid');
const bin = () => t(bring.bin === false ? 'bring_no_bin' : 'bring_bin');

/** The server has to be told which film, and an old file goes: that is said before it does. Each row names that file, so
 *  that one that has come meanwhile stays. */
async function bring(rows, title, replaces, first = []) {
  if (replaces && !await ask([...first, t('bring_ask', { title: `\u2068${title}\u2069` }), ' ', bin()], t('bring_yes'))) return false;
  const { work } = await post('bring', { rows, confirm: true });
  tell(t('bring_begun'));
  follow(work);
  return true;
}
async function want(saga, parts) {
  const { work } = await post('want', { saga, parts });
  tell(t('want_begun'));
  follow(work);
}
async function decide(what, key, title, then) {
  await post('decide', { what, key: String(key), title });
  tell(t('decided_' + what, { title: `\u2068${title}\u2069` }), t('undo'), async () => { await post('decide', { what, key: String(key), title, back: true }); await then(); });
  await then();
}

// ---- home

let step = 0;
const HOURS = 5;

function planned(p) {
  const film = p.about, key = p.kind === 'poor' ? `poor/${p.of}` : p.kind === 'part' ? '' : `all/${p.tool}.${p.group}.${p.id}`;
  const have = p.kind === 'part' ? many('of_parts', p.have) : p.kind === 'short' ? many('minutes', p.length) : p.kind === 'dub_only' ? p.spoken.map(tongue).join(t('comma')) || film.sharp : p.kind === 'arrived' && p.spoken.length ? `${film.sharp}${t('comma')}${p.spoken.map(tongue).join(t('comma'))}` : film.sharp;
  const wish = p.kind === 'part' ? t('whole_series') : p.kind === 'short' ? many('minutes', film.min) : p.kind === 'poor' ? p.come?.sharp || t('best_copy') : p.kind === 'arrived' ? p.come.sharp + (p.come.languages.includes(p.language) ? t('comma') + tongue(p.language) : '') : tongue(p.language);
  const why = p.kind === 'part' ? sentence('why_part', { saga: p.saga }) : p.kind === 'poor' ? sentence('why_poor', { rating: film.rating, sharp: film.sharp }) : p.kind === 'arrived' ? [p.notes[0].name, t('comma'), t(p.fault !== 'dub_only' ? 'why_arrived_other' : p.come.languages.includes(p.language) ? 'why_arrived' : 'why_arrived_unsaid')] : [p.notes[0].name, '. ', p.notes[0].text, '. ', t('why_' + p.kind)];
  return { film, key, have, wish, why, title: film.title, sub: t('plan_' + p.kind) };
}

async function homePage(mine) {
  let before = '';
  const draw = async () => {
    const data = await get('today');
    const same = JSON.stringify({ ...data, clock: 0 });
    if (mine !== turn || same === before) return;
    before = same;
    bring.bin = data.bin;
    if (!data.servers.some(s => s !== 'plex')) { put(mine, first()); return; }
    if (!data.taken) { put(mine, h('div', { class: 'wrap' }, heading(t('home')), notice(data), h('p', { class: 'dim' }, t('first_read')))); return; }
    paint(data);
  };
  const paint = data => {
    const one = data.plan[step = Math.min(step, Math.max(0, data.plan.length - 1))], p = one && planned(one);
    const leave = async () => {
      if (one.kind === 'part') await decide('parts', one.part.tmdb, p.title, draw);
      else if (one.kind === 'poor') await decide('fine', one.of, p.title, draw);
      else { const { before: old } = await post('aside', { tool: one.tool, group: one.group, id: one.id }); tell(t('left_out', { title: `\u2068${p.title}\u2069` }), t('undo'), async () => { await post('back', { tool: one.tool, group: one.group, id: one.id, before: old }); await draw(); }); await draw(); }
    };
    const come = one?.kind === 'arrived' || one?.come?.here;
    const act = !one ? '' : come ? button(t('bring_it'), async () => { await bring([{ n: one.come.n, of: one.of, file: one.come.file }], p.title, true, beware(one.come, one.language)); }, { class: 'btn go' })
      : one.kind === 'part' ? button(t('want_it'), async () => { await want(data.plan[step].saga_id, [one.part.tmdb]); }, { class: 'btn go' }) : h('a', { class: 'btn go', href: `#/fix/${p.key}/search` }, icon('search'), t('find_copy'));
    const lane = (key, where, art, text) => h('a', { class: 'lane', href: where }, h('div', { class: 'fan' }, art.map(a => poster(a))), h('h3', {}, t('lane_' + key), h('span', { class: 'n' }, number(data.lanes[key].count))), h('p', { class: 'sm dim' }, text));
    put(mine, notice(data), data.notes.map(n => h('p', { class: 'notice' }, sentence('note_' + n.code, { file: n.file, detail: n.detail }))),
      data.troubles.map(x => h('p', { class: 'notice' }, h('a', { href: '#/tool/' + x.id }, sentence('head_trouble', { name: x.name, state: of('states', x.state) })))),
      one ? h('section', { class: 'hero' }, wide(p.film.art), h('div', { class: 'say' }, h('p', { class: 'kick' }, t('step_today', { what: p.sub })), h('h1', {}, latin(p.title)), h('p', { class: 'why' }, p.why), come && h('p', { class: 'xs faint name', dir: 'ltr', css: { 'margin-bottom': '14px' } }, one.come.release),
        h('dl', { class: 'swap' }, h('div', {}, h('dt', {}, t('have_now')), h('dd', {}, p.have)), icon('arrow'), h('div', {}, h('dt', {}, t('wished')), h('dd', {}, p.wish))),
        h('div', { class: 'row' }, act, come && h('a', { class: 'btn', href: `#/fix/${p.key}/search` }, t('find_better')), button(t(one.kind === 'part' ? 'not_wanted' : 'copy_is_fine'), leave), data.plan.length > 1 && button(t('next_step'), async () => { step = (step + 1) % data.plan.length; paint(data); }, { class: 'btn quiet' }))),
        h('div', { class: 'plan' }, h('h2', {}, t('plan_today')), h('p', { class: 'sm dim' }, t('plan_text')), h('ol', {}, data.plan.map((x, i) => { const q = planned(x); return h('li', { 'aria-current': i === step && 'step', 'data-row': i }, h('button', { type: 'button', onclick: () => { step = i; paint(data); } }, poster(q.film.art), h('span', {}, h('b', { dir: 'auto' }, q.title), h('span', { class: 'sm dim' }, q.sub)))); }))))
        : h('div', { class: 'wrap' }, heading(t('all_well'), t('plan_empty'))),
      h('div', { class: 'wrap' }, h('div', { class: 'lanes' }, lane('fix', '#/fix', data.lanes.fix.art, t('lane_fix_text', { dubs: number(data.lanes.fix.kinds.dub_only), shorts: number(data.lanes.fix.kinds.short) })), lane('part', '#/sagas', data.lanes.part.art, t('lane_part_text')),
        lane('poor', '#/fix/poor', data.lanes.poor.art, t('lane_poor_text')), lane('stuck', '#/down', data.lanes.stuck.art, t('lane_stuck_text'))),
        data.recent.length > 0 && h('section', { class: 'sec' }, h('header', {}, h('h2', {}, t('arrived_last')), h('a', { class: 'link sm', href: '#/tonight' }, t('pick_tonight'))), h('div', { class: 'shelf' }, data.recent.map(x => label(x.art, x.title, [x.sharp, t('comma'), size(x.size)])))),
        h('div', { class: 'two sec' }, h('section', {}, h('header', {}, h('h2', {}, t('at_night'))), data.night.length ? night(data.night) : h('p', { class: 'dim' }, t('night_none'), ' ', h('a', { class: 'link', href: '#/tools' }, t('tools')))),
          h('section', {}, h('header', {}, h('h2', {}, t('space_where')), h('a', { class: 'link sm', href: '#/space' }, t('details'))), h('div', { class: 'bar' }, KINDS.map(([k, c]) => h('i', { class: c, css: { flex: `${data.kinds[k][1]} 1 0` } }))),
            h('ul', { class: 'leg' }, KINDS.map(([k, c]) => h('li', {}, h('i', { class: c }), t('kind_' + k), h('span', { class: 'sm dim n' }, many(k === 'series' ? 'series' : 'films', data.kinds[k][0])), h('span', { class: 'n' }, size(data.kinds[k][1])))))))));
  };
  await draw();
  renewing(mine, draw);
  every(20, mine, draw);
}
const KINDS = [['4K', 'q4'], ['1080p', 'q1'], ['less', 'qs'], ['series', 'qt']];

/** What runs while everybody sleeps, on a line of hours that is as long as it has to be. */
function night(jobs) {
  const at = jobs.map(j => (Number(j.time.slice(0, 2)) * 60 + Number(j.time.slice(3)) + 720) % 1440), from = Math.floor(Math.min(...at) / 60) * 60, until = Math.max(...jobs.map((j, i) => at[i] + (j.length || 0) / 60), from + 120);
  const span = Math.ceil((until - from) / 60) * 60, hours = Array.from({ length: Math.min(HOURS, span / 60) }, (_, i) => from + i * span / Math.min(HOURS, span / 60)), side = 'inset-inline-start';
  return h('div', { class: 'night' }, h('div', { class: 't' }, hours.map(m => h('span', { class: 'n' }, clockOf((m + 720) % 1440)))), h('ul', { class: 'g' }, jobs.map((j, i) => h('li', {}, h('a', { class: 'job' + (['failed', 'unfinished', 'lost', 'missed'].includes(j.state) ? ' w' : ''), href: '#/tool/' + j.id,
    css: { [side]: `${Math.min(62, (at[i] - from) / span * 100)}%`, 'min-width': `${(j.length || 0) / 60 / span * 100}%` } }, bdi(j.name), h('small', { class: 'n' }, j.time, j.length ? [t('comma'), length(j.length)] : ''))))));
}
const clockOf = m => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(Math.round(m % 60)).padStart(2, '0')}`;

const first = () => h('div', { class: 'wrap' }, heading(t('first_step'), t('first_step_text')), h('a', { class: 'btn go', href: '#/settings' }, t('first_step_go')));

// ---- repairs

const TABS = [['all', () => true], ['come', r => r.come], ['dub_only', r => r.kind === 'dub_only'], ['short', r => r.kind === 'short'], ['wrong', r => !['dub_only', 'short', 'poor'].includes(r.kind)]];
const rowKey = r => r.kind === 'poor' ? String(r.of) : [r.tool, r.group, r.id].join('.');

async function fixPage(mine, tab = 'all', key = '', does = '') {
  const levels = { look: 'medium', info: 'info' }[tab] || 'high', aside = tab === 'aside', broad = () => innerWidth > 820;   // on a phone the list and the row are two pages
  const asks = () => get('repair', { levels, aside: aside ? 1 : 0, poor: tab === 'poor' ? 1 : 0 }), hunt = { words: '', shown: 60 };   // what is searched for, and how many rows are out
  let data = await asks(), rows, before = '', open = ['', ''];
  if (mine !== turn) return;
  const filter = (TABS.find(x => x[0] === tab) || TABS[0])[1], top = h('div', { class: 'wrap' }), tabs = h('div', { class: 'tabs' }), list = h('div', { class: aside ? 'wrap' : 'rowsbox' }), detail = h('div', { class: 'det' });
  const fitting = () => rows.filter(r => filter(r) && (!hunt.words || (r.title + ' ' + (r.file || '')).toLocaleLowerCase().includes(hunt.words.trim().toLocaleLowerCase())));
  const chosen = () => rows.find(r => rowKey(r) === key), choosing = () => detail.querySelector('.cand > *');   // copies are asked for, or stand there
  const link = (name, text, count) => h('a', { href: '#/fix/' + name, 'aria-current': name === tab && 'page' }, text, h('span', { class: 'n' }, number(count)));
  const search = h('input', { type: 'search', class: 'inp', placeholder: t('search'), 'aria-label': t('search'), value: hunt.words, oninput: () => { hunt.words = search.value; hunt.shown = 60; drawList(); } });
  const drawTop = () => {
    swap(top, notice(data), heading(t('fix'), data.made ? t('made', { time: moment(data.made) }) : t('no_result'), button(t('check_now'), async () => { await post('run', { id: 'library-check', action: 'check' }); tell(t('check_begun')); checked(); }, { class: 'btn small' })));
    swap(tabs, levels === 'high' && !aside && tab !== 'poor' ? TABS.map(([name, fits]) => link(name, t('tab_' + name), rows.filter(fits).length)) : link('all', t('tab_all'), data.counts.high), link('poor', t('tab_poor'), data.counts.poor), link('look', t('tab_look'), data.counts.medium), link('info', t('tab_info'), data.counts.info), link('aside', t('aside'), data.counts.aside));
  };
  const drawList = () => {
    if (aside) { swap(list, asideList(data.aside, read)); return; }
    const found = fitting();
    if (!key && broad() && found.length) key = rowKey(found[0]);
    const shown = Math.max(hunt.shown, found.findIndex(r => rowKey(r) === key) + 1);
    swap(list, found.length ? [found.slice(0, shown).map(r => h('a', { href: `#/fix/${tab}/${encodeURIComponent(rowKey(r))}`, 'aria-current': rowKey(r) === key && 'true', 'data-row': rowKey(r) }, poster(r.art, r.art ? '' : r.title), h('span', {}, h('b', { dir: 'auto' }, r.title), h('span', { class: 'sm dim' }, brief(r)), r.come && h('span', { class: 'sm link' }, t(r.come.here ? 'come_here' : 'come_on_way'))))),
      found.length > shown && button(t('more', { count: Math.min(100, found.length - shown) }), async () => { hunt.shown = shown + 100; drawList(); }, { class: 'btn small more' })] : h('p', { class: 'dim empty' }, t(hunt.words ? 'clean' : 'nothing_here')));
  };
  const drawDetail = () => {
    const r = chosen(), now = [key, JSON.stringify(r) || ''];
    detail.closest('.md')?.classList.toggle('open', !!location.hash.split('/')[3] && (!!r || !!choosing()));
    if (now[0] === open[0] && !does && (now[1] === open[1] || choosing())) return;   // where somebody chooses a copy, nothing moves
    swap(detail, r ? oneFix(r, gone, () => `#/fix/${tab}`, does) : '');
    if (now[0] !== open[0]) detail.scrollTop = 0;
    if (does) history.replaceState(null, '', `#/fix/${tab}/${encodeURIComponent(key)}`);   // the search is made once, and not again with the page
    open = now; does = '';
  };
  /** The row that was open is not there any more. The one that took its place is opened, or on a phone the list, there. */
  const leave = at => {
    const left = fitting(), next = left[Math.min(Math.max(at, 0), left.length - 1)];
    key = broad() && next ? rowKey(next) : '';
    history.replaceState(null, '', `#/fix/${tab}${key ? '/' + encodeURIComponent(key) : ''}`);
    return () => { if (!key && next) [...list.children].find(x => x.dataset.row === rowKey(next))?.scrollIntoView({ block: 'center' }); };
  };
  const draw = () => { drawTop(); drawList(); if (!aside) drawDetail(); };
  const take = now => { data = now; bring.bin = data.bin; rows = tab === 'poor' ? data.poor : data.rows; };
  const read = async () => {
    const now = await asks(), same = JSON.stringify(now);
    if (mine !== turn) return;
    if (same !== before) {
      const at = fitting().findIndex(r => rowKey(r) === key);
      before = same;
      take(now);
      const there = key && !chosen() && !choosing() && leave(at);
      draw();
      if (there) there();
    }
    counted = 0;
    count();
  };
  const gone = async (r, what) => {
    const at = fitting().findIndex(x => rowKey(x) === rowKey(r));
    await what();
    if (mine !== turn) return;
    rows = rows.filter(x => rowKey(x) !== rowKey(r));
    const there = rowKey(r) === key && leave(at);
    draw();
    if (there) there();
    await read();   // the numbers of the other lists have changed too
  };
  const checked = async () => {
    for (let state = 'running'; busy({ state });) {
      await new Promise(done => setTimeout(done, 3000));
      if (mine !== turn) return;
      try { ({ state } = await get('tool', { id: 'library-check' })); if (!busy({ state })) await read(); } catch (error) { if (!(error instanceof Wrong)) throw error; }
    }
  };
  take(data);
  before = JSON.stringify(data);
  put(mine, top, tabs, aside ? list : h('div', { class: 'md' }, h('div', { class: 'list' }, h('div', { class: 'find' }, search), list), detail));
  draw();
  renewing(mine, read);
  if (tab !== 'info') every(60, mine, read);   // that one is long, and nobody waits for it
  if (aside) return;
  list.querySelector('[aria-current]')?.scrollIntoView({ block: 'center' });
  /** Another row of the same list: the page stays, with what is searched for and the place in the list. */
  fixPage.goes = (name, to = 'all', row = '', act = '') => {
    if (mine !== turn || name !== 'fix' || to !== tab || act || !row && broad()) return false;
    const last = key;
    key = decodeURIComponent(row);
    drawList(); drawDetail();
    count();
    if (broad()) return true;
    page.focus({ preventScroll: true });
    if (key) window.scrollTo(0, 0); else [...list.children].find(x => x.dataset.row === last)?.scrollIntoView({ block: 'center' });
    return true;
  };
}
fixPage.goes = () => false;

function brief(r) {
  if (r.kind === 'poor') return `${r.about.sharp}${t('comma')}${t('rated', { rating: r.about.rating })}`;
  if (r.kind === 'dub_only' && r.spoken.length) return t('brief_dub', { spoken: r.spoken.map(tongue).join(t('and')), language: tongue(r.language) });
  if (r.kind === 'short' && r.length && r.about && r.server === 'radarr') return t('brief_short', { has: r.length, whole: r.about.min });
  return [r.server === 'sonarr' && r.where ? [bdi(r.where), t('comma')] : '', r.notes[0]?.name, r.notes[0]?.text ? ': ' + r.notes[0].text : ''];
}

/** One finding: the film, what is wrong with its file, and what can be done about it. */
function oneFix(r, gone, back, does) {
  const film = r.server === 'radarr' && r.about, poor = r.kind === 'poor', found = h('div', { class: 'cand' }), table = h('div'), good = [];
  const search = async () => {
    table.hidden = true;
    found.replaceChildren(h('h3', {}, t('copies')), h('p', { class: 'dim wait' }, t('copies_wait')));
    let rows, word;
    try { ({ rows, search: word } = await post('candidates', { server: r.server, of: r.of, file: r.id || '' })); }
    catch (error) { found.replaceChildren(); table.hidden = false; throw error; }
    const best = rows.findIndex(x => x.fits);
    found.replaceChildren(h('h3', {}, t('copies')), h('p', { class: 'sm dim' }, rows.length ? t('copies_text') : t('copies_none')), h('ul', {}, rows.map((x, i) => h('li', { class: i === best ? 'best' : '' }, h('span', { class: 'rq' }, x.sharp), h('div', {}, h('span', {}, latin(x.quality), x.languages.length ? [t('comma'), x.languages.map(tongue).join(t('comma'))] : '', i === best && h('span', { class: 'sm link' }, ' ', t('best_fit')), !x.right && h('span', { class: 'sm warn' }, ' ', t('other_language'))),
      h('div', { class: 'xs faint name', dir: 'ltr' }, x.release)), h('span', { class: 'n sm' }, size(x.size)), h('span', { class: 'sm dim n' }, x.peers === null ? '' : many('peers', x.peers)), button(t('grab'), async () => {
        if (!await ask([h('span', { class: 'name sm dim', dir: 'ltr' }, x.release), foreign(x, r.language), ' ', t('grab_ask', { title: `\u2068${r.title}\u2069`, server: titled(r.server) }), r.server === 'radarr' ? ' ' + bin() : ''], t('grab'))) return;
        await post('grab', { search: word, n: x.n, confirm: true }); tell(t('grab_begun'));
      }, { class: i === best ? 'btn small go' : 'btn small' })))));
  };
  if (film) good.push([t('row_sharp'), film.sharp || t('unknown'), poor || film.sharp !== '4K' ? t('best_copy') : film.sharp, !poor], [t('row_sound'), (r.spoken || []).map(tongue).join(t('comma')) || t('unknown'), tongue(r.language), r.kind !== 'dub_only'], [t('row_length'), r.length ? many('minutes', r.length) : t('unknown'), film.min ? many('minutes', film.min) : t('unknown'), r.kind !== 'short'], [t('row_size'), film.size ? size(film.size) : t('unknown'), t('by_copy'), true]);
  if (good.length) table.replaceChildren(h('table', { class: 'cmp' }, h('tr', {}, h('th'), h('th', {}, t('have_now')), h('th', {}, t('wished'))), good.map(([name, has, wish, fits]) => h('tr', {}, h('td', {}, name), h('td', { class: !fits && 'x' }, has), h('td', { class: !fits && 'ok' }, wish)))));
  const undoes = async days => {
    if (poor) { await post('decide', { what: 'fine', key: String(r.of), title: r.title }); tell(t('decided_fine', { title: `\u2068${r.title}\u2069` }), t('undo'), async () => { await post('decide', { what: 'fine', key: String(r.of), title: r.title, back: true }); await renew(); }); return; }
    const { before } = await post('aside', { tool: r.tool, group: r.group, id: r.id, ...(days && { days }) });
    tell(t('left_out', { title: `\u2068${r.title}\u2069` }), t('undo'), async () => { await post('back', { tool: r.tool, group: r.group, id: r.id, before }); await renew(); });
  };
  const can = r.of && (r.server === 'radarr' || r.group === 'files'), here = r.come?.here, find = can && button([icon('search'), t(here ? 'find_better' : 'find_copy')], search, { class: here ? 'btn' : 'btn go' });
  if (does === 'search' && find) queueMicrotask(() => find.click());
  return [wide(r.art), h('div', { class: 'in' }, h('a', { class: 'btn quiet small up', href: back() }, icon('back'), t('back_list')), h('div', { class: 'top' }, poster(r.art, r.title), h('div', {}, h('h2', {}, latin(r.title)), !film && r.where && h('p', { class: 'dim' }, bdi(r.where)),
    film && h('p', { class: 'dim' }, [film.year, genres(film.genres), film.rating && t('rated', { rating: film.rating })].filter(Boolean).flatMap((x, i) => i ? [t('comma'), x] : [x])),
    poor ? h('p', { class: 'cause' }, t('why_loved')) : r.notes.map(n => h('p', { class: 'cause' }, h('b', {}, n.name), n.text ? [': ', n.text] : '')),
    r.come && h('p', { class: 'got' }, icon(here ? 'check' : 'down'), h('span', {}, h('b', {}, t(here ? 'come_here_long' : 'come_on_way_long')), ' ', h('span', { class: 'dim' }, latin(r.come.quality), t('comma'), size(r.come.size), !here && r.come.part > 0 ? [t('comma'), bdi(r.come.part + '%')] : ''), h('span', { class: 'xs faint name', dir: 'ltr', css: { display: 'block' } }, r.come.release))),
    h('div', { class: 'row' }, here && button(t('bring_it'), async () => { await bring([{ n: r.come.n, of: r.of, file: r.come.file }], r.title, true, beware(r.come, r.language)); }, { class: 'btn go' }), find, button(t('copy_is_fine'), () => gone(r, () => undoes()), { title: t('right_help') }), !poor && button(t('later'), () => gone(r, () => undoes(30)), { title: t('later_help'), class: 'btn quiet' }),
      r.link && h('a', { class: 'btn quiet', href: r.link, target: '_blank', rel: 'noopener noreferrer' }, r.server ? t('open_in', { name: titled(r.server) }) : t('open')), r.plex && h('a', { class: 'btn quiet', href: r.plex, target: '_blank', rel: 'noopener noreferrer' }, t('open_in', { name: 'Plex' }))))),
    table, found, r.file && h('p', { class: 'xs faint path', dir: 'ltr' }, r.file))];
}

function asideList(rows, again) {
  if (!rows.length) return h('p', { class: 'dim empty' }, t('aside_none'));
  const back = r => r.what === 'finding' ? post('back', { tool: r.tool, group: r.group, id: r.id }) : post('decide', { what: r.what, key: r.key, title: r.title, back: true });
  return h('ul', { class: 'plain' }, rows.map(r => h('li', { 'data-row': [r.what, r.tool, r.group, r.id || r.key].join('.') }, h('div', {}, h('b', { dir: 'auto' }, r.title || t('nameless', { id: r.id || r.key })), r.where && h('span', { class: 'dim' }, ' ', bdi(r.where)), h('div', { class: 'sm dim' }, of('aside_what', r.what), t('comma'), r.until ? t('until', { time: moment(r.until) }) : t('for_good'))), button(t('put_back'), async () => { await back(r); await again(); }, { class: 'btn small' }))));
}

// ---- series of films

async function sagasPage(mine, kind = 'one') {
  let data = await get('sagas', { kind }), shown = 24;
  if (mine !== turn) return;
  const tabs = h('div', { class: 'tabs in' }), box = h('div', { class: 'sagas' }), more = h('div', { class: 'row end' }), again = async () => { data = await get('sagas', { kind }); if (mine === turn) draw(); };
  const part = p => h('li', { class: { missing: 'gap', soon: 'soon' }[p.state] || '' }, p.art ? poster(p.art, p.title) : h('span', { class: 'p none', dir: 'auto' }, p.title), h('small', {}, p.state === 'missing' ? t(p.asked ? 'part_asked' : 'part_missing') + ' ' : p.state === 'soon' ? t('part_soon') + ' ' : '', h('span', { class: 'n' }, p.year || '')));
  const saga = s => {
    const gone = s.parts.filter(p => p.state === 'missing'), open = gone.filter(p => !p.asked);
    return h('article', { class: 'saga', 'data-row': s.id }, h('header', {}, h('div', {}, h('h3', {}, latin(s.title)), h('p', { class: 'sm dim' }, gone.length ? [t('has_parts', { have: s.have, all: s.have + s.gone }), t('comma'), t('lacks'), ' ', latin(gone.slice(0, 2).map(p => p.title).join(' · ')), gone.length > 2 ? ' ' + t('and_more', { count: gone.length - 2 }) : ''] : many('parts', s.have))),
      open.length > 0 && h('div', { class: 'row tight' }, button(t('not_wanted'), async () => { for (const p of open) await post('decide', { what: 'parts', key: String(p.tmdb), title: p.title });
        tell(t('decided_parts', { title: `\u2068${open[0].title}\u2069` }), t('undo'), async () => { for (const p of open) await post('decide', { what: 'parts', key: String(p.tmdb), title: p.title, back: true }); await again(); }); await again(); }, { class: 'btn small quiet' }), button(t(open.length > 1 ? 'want_them' : 'want_it_short'), () => want(s.id, open.map(p => p.tmdb)), { class: 'btn small' }))), h('ul', { class: 'parts' }, s.parts.map(part)));
  };
  const draw = () => {
    swap(tabs, ['one', 'more', 'complete'].map(k => h('a', { href: '#/sagas/' + k, 'aria-current': k === kind && 'page' }, t('sagas_' + k), h('span', { class: 'n' }, number(data.counts[k])))));
    swap(box, data.rows.length ? data.rows.slice(0, shown).map(saga) : h('p', { class: 'dim empty' }, t('nothing_here')));
    swap(more, data.rows.length > shown && button(t('more', { count: Math.min(24, data.rows.length - shown) }), async () => { shown += 24; draw(); }));
  };
  put(mine, h('div', { class: 'wrap' }, notice(data), heading(t('sagas'), t('sagas_text')), tabs, box, more));
  draw();
  renewing(mine, again);
}

// ---- downloads

async function downPage(mine) {
  let before = '', data;
  const open = new Set(), taught = {}, top = h('div'), active = h('div'), stuck = h('div');
  const row = (g, r) => {
    const films = r.server === 'radarr', known = taught[r.n], choices = h('div', { class: 'choices' });
    if (known) choices.append(...(known.length ? known.map(m => h('div', {}, h('span', {}, latin(m.title), ' ', h('span', { class: 'n dim' }, m.year || ''), m.file ? h('span', { class: 'sm warn' }, ' ', t('is_there_already')) : ''), button(t('bring_as'), async () => { if (await bring([{ n: r.n, tmdb: m.tmdb, file: m.file }], m.title, !!m.file, beware({ ...m, release: r.release, sharp: r.sharp }, m.language))) delete taught[r.n]; }, { class: 'btn small' }))) : [h('p', { class: 'sm dim' }, t('taught_none'))]));
    return h('li', { 'data-row': r.server + r.n }, poster(r.art, r.art ? '' : '…'), h('div', {}, r.title ? h('b', {}, latin(r.title), ' ', h('span', { class: 'n dim' }, r.year || '')) : h('b', { class: 'dim' }, t('nobody_knows')), h('div', { class: 'xs faint name', dir: 'ltr' }, r.release), r.has && !r.doubt && h('div', { class: 'sm ' + (r.helps ? 'link' : 'dim') }, t({ sharper: 'better_than', language: 'helps_language', fault: 'helps_fault' }[r.helps] || 'not_better', { has: r.has, language: tongue(r.language) })), r.doubt && h('div', { class: 'sm warn' }, t('bring_doubt')), !r.right && h('div', { class: 'sm warn' }, foreign(r, r.language)), choices), h('span', { class: 'sm n' }, r.sharp, t('comma'), size(r.size)),
      r.busy ? h('span', { class: 'sm dim' }, t('bring_busy')) : h('div', { class: 'row tight' }, films && r.of && !['packed', 'disc', 'sample', 'done'].includes(g.cause) && button(t('bring_short'), () => bring([{ n: r.n, of: r.of, file: r.file }], r.title, !!r.file, beware(r, r.language)), { class: r.ready ? 'btn small go' : 'btn small' }), films && ['title', 'unread', 'other'].includes(g.cause) && !known && button(t(r.of ? 'other_film' : 'who_is_it'), async () => { taught[r.n] = (await post('recognise', { n: r.n })).rows; draw(); }, { class: 'btn small' }),
        button(t('hide'), () => decide('hidden', r.key, r.title || r.release, look), { class: 'btn small quiet' })));
  };
  const group = g => {
    const faces = g.rows.filter(r => r.art).slice(0, 5), is = open.has(g.cause), sure = g.rows.filter(r => r.ready);
    return h('article', { class: 'grp' + (is ? ' open' : ''), 'data-row': g.cause }, h('div', { class: 'about' }, h('div', {}, h('h3', {}, h('span', { class: 'n' }, number(g.count)), of('stuck', g.cause)), h('p', { class: 'sm dim' }, of('stuck_text', g.cause))), h('div', { class: 'fan5' }, faces.map(r => poster(r.art))),
      h('div', { class: 'row tight' }, sure.length > 0 && button(t('bring_sure', { count: sure.length }), () => bring(sure.map(r => ({ n: r.n, of: r.of, file: 0 })), '', false), { class: 'btn go' }), g.cause === 'worse' && button(t('hide_all'), async () => { if (!await ask(t('hide_all_ask', { count: many('downloads', g.count) }), t('hide'))) return; await post('hide', { cause: g.cause }); await look(); }), button(t(is ? 'fold' : 'show_them'), async () => { if (is) open.delete(g.cause); else open.add(g.cause); draw(); }, { 'aria-expanded': String(is) }))),
      is && h('ul', { class: 'rows' }, g.rows.map(r => row(g, r))), is && g.count > g.rows.length && h('p', { class: 'sm dim' }, t('first_only', { count: g.rows.length })));
  };
  const draw = () => {
    const all = data.stuck.reduce((n, g) => n + g.count, 0), bytes = data.stuck.reduce((n, g) => n + g.size, 0);
    swap(top, notice(data), heading(t('down'), t('down_text', { active: many('downloads', data.active.length), waits: many('downloads', data.waits) }), Object.entries(data.pages).map(([s, url]) => h('a', { class: 'btn small quiet', href: url, target: '_blank', rel: 'noopener noreferrer' }, t('open_in', { name: s[0].toUpperCase() + s.slice(1) })))));
    swap(active, data.active.length ? h('ul', { class: 'dl' }, data.active.slice(0, 12).map(a => h('li', { 'data-row': a.server + a.n }, poster(a.art), h('div', {}, h('b', {}, latin(a.title || a.release)), a.server === 'sonarr' && a.season !== null && h('span', { class: 'dim' }, t('comma'), t('season', { number: a.season })), h('div', { class: 'xs faint name', dir: 'ltr' }, a.release)), h('div', { class: 'bar' }, h('i', { class: 'q4', css: { width: a.part + '%' } })), h('span', { class: 'n' }, bdi(a.part + '%')), h('span', { class: 'sm dim n' }, ahead(a.rest))))) : h('p', { class: 'dim' }, t('down_none')));
    swap(stuck, data.failed.length > 0 && h('section', { class: 'sec' }, h('header', {}, h('h2', {}, t('work_left')), button(t('clear_list'), async () => { await post('clear'); await look(); }, { class: 'btn small quiet' })), h('ul', { class: 'plain' }, data.failed.map(j => h('li', { 'data-row': 'j' + j.id }, h('div', {}, ended(j)), h('span', { class: 'sm faint' }, moment(j.at)))))), all > 0 && h('section', { class: 'sec' }, h('header', {}, h('h2', {}, t('lane_stuck')), h('span', { class: 'dim sm' }, many('downloads', all), t('comma'), size(bytes))), data.stuck.map(group)));
  };
  const look = async () => { const now = await get('downloads'), same = JSON.stringify(now); if (mine !== turn || same === before) return; before = same; data = now; bring.bin = data.bin; draw(); };
  put(mine, h('div', { class: 'wrap' }, top, active, stuck));
  await look();
  renewing(mine, look);
  every(15, mine, look);
}

// ---- an evening

const evening = { minutes: '130', mood: 'any', family: '0', from: 0 };
async function tonightPage(mine) {
  let data;
  const ask = h('p', { class: 'ask' }), picks = h('div', { class: 'picks' }), under = h('div', { class: 'row under' });
  const choose = (name, values) => h('select', { 'aria-label': t('evening_' + name), name, onchange: async e => { evening[name] = e.target.value; evening.from = 0; await read(); } }, values.map(v => h('option', { value: v, selected: v === evening[name] }, of('evening_of_' + name, v))));
  const pick = (f, big) => h('article', { class: 'pick' }, h('img', { src: picture(f.art, big ? 'fan' : 'large'), alt: '', onerror: e => e.target.remove() }), h('div', {}, h('h2', {}, latin(f.title)), h('p', { class: big ? '' : 'sm' }, many('minutes', f.min), t('comma'), genres(f.genres), t('comma'), t('rated', { rating: f.rating })), big && h('p', { class: 'sm' }, t('evening_ends', { sharp: f.sharp, end: ends(f.min) })), f.plex && h('a', { class: big ? 'btn go' : 'btn small', href: f.plex, target: '_blank', rel: 'noopener noreferrer' }, icon('play'), t('play_in_plex'))));
  const ends = minutes => { const [hour, minute] = data.clock.split(':').map(Number), start = Math.max(hour * 60 + minute, 0); return clockOf((start + minutes) % 1440); };
  const draw = () => {
    const rows = data.rows, at = i => rows[(evening.from + i) % rows.length];
    swap(ask, phrase('evening_ask', { minutes: choose('minutes', ['100', '130', '165', '400']), mood: choose('mood', ['any', 'light', 'tense', 'big', 'deep']), family: choose('family', ['0', '1']) }));
    picks.replaceChildren(...(rows.length ? [pick(at(0), true), ...(rows.length > 2 ? [pick(at(1)), pick(at(2))] : [])] : [h('p', { class: 'dim empty' }, t('evening_none'))]));
    swap(under, rows.length > 3 && button(t('evening_others'), async () => { evening.from = (evening.from + 3) % rows.length; draw(); }, { class: 'btn go' }), rows.length > 0 && h('span', { class: 'dim sm' }, many('fits', data.count)), !data.plex && h('span', { class: 'faint sm' }, t(data.servers.includes('plex') ? 'evening_plex_none' : 'evening_plex')));
  };
  const read = async () => {
    const found = await get('tonight', evening);
    if (mine !== turn) return;
    data = found;
    // The best forty come first, in another order each evening.
    const day = new Date().toDateString() + evening.mood, luck = r => [...(day + r.id)].reduce((n, c) => (n * 31 + c.charCodeAt(0)) % 99991, 7);
    data.rows = [...data.rows.slice(0, 60).sort((a, b) => luck(a) - luck(b)), ...data.rows.slice(60)];
    draw();
  };
  put(mine, h('div', { class: 'wrap' }, heading(t('tonight')), ask, picks, under));
  await read();
}
/** A sentence with something to press in the place of its values. */
const phrase = (key, parts) => t(key).split(/(\{\w+\})/).map(x => parts[x.slice(1, -1)] && x[0] === '{' ? parts[x.slice(1, -1)] : x);

// ---- space

async function spacePage(mine) {
  const data = await get('space');
  const disk = data.disk, most = Math.max(...data.days.map(d => d[1]), 1), day = d => new Date(d + 'T12:00').toLocaleDateString(place(), { day: 'numeric', month: 'long' });
  const parts = [...KINDS.map(([k, c]) => [c, data.kinds[k][1], t('kind_' + k)]), ...(disk ? [['qo', disk.other, t('kind_other')], ['qf', disk.free, t('kind_free')]] : [])].filter(p => p[1] > 0);
  const largest = (title, rows, line) => rows.length > 0 && h('section', { class: 'sec', id: title }, h('header', {}, h('h2', {}, t(title))), h('div', { class: 'shelf' }, rows.map(f => label(f.art, f.title, line(f)))));
  const free = [['stuck', data.stuck[0], data.stuck[1], '#/down'], ['heavy', data.heavy[0], data.heavy[1], ''], ['large', data.large[0], data.large[2], '']].filter(x => x[1]);
  put(mine, h('div', { class: 'wrap' }, notice(data), heading(t('space'), disk ? [disk.until ? phrase('space_text', { size: size(disk.until), limit: bdi(disk.limit + '%') }) : t('space_over', { limit: disk.limit + '%' }), ' ', disk.until && disk.days !== null && disk.days < 400 ? t('space_days', { days: many('days', disk.days) }) : ''] : ''),
    h('div', { class: 'vol' }, parts.map(([c, bytes, name]) => h('div', { class: c, css: { flex: `${bytes} 1 0` } }, h('b', { class: 'n' }, size(bytes)), h('span', { class: 'xs' }, name)))),
    h('div', { class: 'two sec' }, h('section', {}, h('header', {}, h('h2', {}, t('space_weeks'))), h('div', { class: 'days' }, data.days.map(([d, bytes]) => h('div', { title: `${day(d)}: ${(bytes / TB).toFixed(2)} TB` }, h('span', { class: 'xs n faint' }, bytes > TB / 20 ? (bytes / TB).toFixed(1) : ''), h('i', { class: bytes ? '' : 'z', css: { height: Math.max(2, bytes / most * 190) + 'px' } }), h('span', { class: 'xs faint n' }, Number(d.slice(8)))))), h('p', { class: 'xs faint' }, t('space_unit'))),
      free.length > 0 && h('section', {}, h('header', {}, h('h2', {}, t('space_free'))), h('ul', { class: 'free' }, free.map(([k, count, bytes, where]) => h('li', {}, h('div', {}, h('b', {}, t('free_' + k)), h('p', { class: 'sm dim' }, many('free_' + k, count))), h('span', { class: 'n big' }, size(bytes)), where ? h('a', { class: 'btn small', href: where }, t('show_them')) : button(t('show_them'), async () => document.getElementById('largest_' + k)?.scrollIntoView({ behavior: 'smooth' }), { class: 'btn small' })))))),
    largest('largest_heavy', data.largest, f => size(f.size)), largest('largest_large', data.series, s => [many('episodes', s.files), t('comma'), size(s.size)])));
}
