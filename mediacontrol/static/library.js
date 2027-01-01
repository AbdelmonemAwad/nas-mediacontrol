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

// The pages about the library: the plan of the day, the repairs, the series of films, an evening, the space.

const heading = (title, text, ...more) => h('div', { class: 'head' }, h('div', {}, h('h1', {}, title), text && h('p', {}, text)), more);
const label = (art, title, sub, more = {}) => h('div', { class: 'film', ...more }, toTitle(art, { class: 'whole-link' }, silentPoster({ art, title }), h('b', { dir: 'auto' }, title), sub && h('span', { class: 'xs faint' }, sub)));
const titled = server => server[0].toUpperCase() + server.slice(1);

/** What stands above a page of the library: that it is being read, or that a server is silent. */
function notice(data) {
  const lines = [data.reading && [t(data.taken ? 'reading_again' : 'reading_first')], !data.reading && data.said && !data.taken && [t('reading_failed'), gap(), latin(data.said)],
    ...Object.entries(data.silent).map(([s, code]) => { const name = s[0].toUpperCase() + s.slice(1); return [of('log_faults', of('log_faults', code) === code ? 'server_silent' : code).replace('{name}', name), t('full_stop'), !(data.unheard || []).includes(s) && [gap(), t('server_quiet')]]; })].filter(Boolean);
  return lines.map((l, i) => h('p', { class: 'notice' }, sign(data.reading && !i ? 'runs' : 'ask', 'small'), h('span', {}, l)));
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
const ended = job => t(`${job.what}_${job.state}`, { title: `\u2068${job.title || many('downloads', 1)}\u2069`, why: job.code ? because(job.code, job.detail) : '' });

/** What has to be known before a file makes room for another one: the name of the new one, and in what it may be less. */
const beware = (r, language) => [h('span', { class: 'name sm dim', dir: 'ltr' }, plainly(r.release)), r.doubt ? t('bring_doubt') + gap() : '', r.has && !r.better && r.has !== r.sharp ? t('bring_less', { has: r.has, sharp: r.sharp }) + gap() : '', foreign(r, language), gap()];
const foreign = (r, language) => !language || r.languages.includes(language) ? '' : r.languages.length ? t('bring_tongue', { spoken: listed(r.languages.map(tongue)), language: tongue(language) }) : t('bring_unsaid');
const bin = () => t(bring.bin === false ? 'bring_no_bin' : 'bring_bin', { server: 'Radarr' });

/** The server has to be told which film, and an old file goes: that is said before it does. Each row names that file, so
 *  that one that has come meanwhile stays. */
async function bring(rows, title, replaces, first = []) {
  if (replaces && !await ask([...first, t('bring_ask', { title: `\u2068${title}\u2069` }), gap(), bin()], t('bring_yes'), '', bring.bin === false)) return false;
  for (const some of portions(rows, 200)) follow((await post('bring', { rows: some, confirm: true })).work);
  tell(t('bring_begun'));
  return true;
}
async function want(saga, parts) {
  const { work } = await post('want', { saga, parts });
  tell(t('want_begun'));
  follow(work);
  return work;
}
async function decide(what, key, title, then) {
  await post('decide', { what, key: String(key), title });
  tell(t('decided_' + what, { title: `\u2068${title}\u2069` }), t('undo'), async () => { await post('decide', { what, key: String(key), title, back: true }); await then(); });
  await then();
}

// ---- home

/** The step of the plan that stands large. `kept`: somebody opened it, so it stays there, also when it is done; `before`:
 *  what was done earlier this day is shown too; `adds`: what a server was asked to add, by the name of its step. */
const homeStep = { name: '', kept: false, before: false, adds: {} };
const homeArt = { of: '', image: null, faces: {} };   // the pictures of the plan: the same ones stay when the page is drawn anew, or they would flicker
const homeFace = p => { const key = p.name + p.about.art, had = homeArt.faces[key]; return had?.naturalWidth ? had : homeArt.faces[key] = poster(p.about.art); };
const homeBusy = what => t({ unpack: 'unpack_busy', drop: 'drop_busy', want: 'want_begun' }[what] || 'bring_busy');
const HOME_ROUND = 4;   // as many steps come at once
const homeSpoken = names => listed(names.slice(0, 3).map(tongue));
const clockOf = m => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(Math.round(m % 60)).padStart(2, '0')}`;

/** What a step says: why it is one, what there is now and what there could be. A side of the comparison is a large word, and
 *  below it a small one with a sign. */
function planned(p) {
  const film = p.about, come = p.come?.here ? p.come : null, where = p.kind !== 'part' && sectionPlace(p.server === 'sonarr' ? 'series' : 'films', 'fix', ...(p.kind === 'poor' ? ['poor', p.of] : ['all', `${p.tool}.${p.group}.${p.id}`]), 'search');
  const own = come && (come.languages.includes(p.language) ? 'ok' : 'ask'), dub = p.spoken?.length ? t('home_only', { what: homeSpoken(p.spoken) }) : t('plan_dub_only');
  const comes = come && [latin(come.sharp), own, come.languages.length ? capital(homeSpoken(come.languages)) : t('home_sound_unknown')];
  const same = { title: film.title, sub: t('plan_' + p.kind), film, where, come };
  if (p.kind === 'part') return { ...same, why: sentence('why_part', { saga: p.saga }), have: [t('has_parts', { have: p.have, all: p.have + 1 }), 'ask', t('plan_part')], wish: [t('whole_series')] };
  if (p.kind === 'poor') return { ...same, why: [sentence('why_poor', { rating: number(film.rating), sharp: film.sharp }), come && [gap(), t('home_sharper_came')]], have: [latin(film.sharp), 'ask', t('kind_less')], wish: comes || [t('best_copy')] };
  if (p.kind === 'short') return { ...same, why: t('home_why_short', { minutes: many('minutes_ahead', p.length), whole: many('minutes', film.min) }), have: [many('minutes', p.length), 'ask', t('plan_short')], wish: [many('minutes', film.min)] };
  if (p.kind === 'dub_only') return { ...same, why: p.spoken.length ? t('home_why_dub', { spoken: homeSpoken(p.spoken), language: tongue(p.language) }) : t('home_why_silent', { language: tongue(p.language) }), have: [p.spoken.length ? capital(homeSpoken(p.spoken)) : latin(film.sharp), 'ask', t('plan_dub_only')], wish: [capital(tongue(p.language)), '', t('home_original')] };
  const fault = p.fault === 'dub_only' ? t(own === 'ok' ? 'home_why_came' : come?.languages.length ? 'home_why_came_dub' : 'home_why_came_unsaid') : p.fault === 'short' ? t('home_why_came_short', { minutes: many('minutes_ahead', p.length), whole: many('minutes', film.min) }) : t('why_arrived_other', { fault: p.notes[0].name });
  return { ...same, why: fault, have: [latin(film.sharp), 'ask', p.fault === 'dub_only' ? dub : p.fault === 'short' ? t('brief_short', { has: p.length, whole: film.min }) : p.notes[0].name], wish: comes || [t('best_copy')] };
}

async function homePage(mine) {
  let before = '', waits = false, asked = 0, drawn = 0, data;
  const boxes = Object.fromEntries(['day', 'lines', 'hero', 'lanes', 'rooms', 'shelf'].map(name => [name, h('div')])), last = h('p', { class: 'read-at only-phone' }), holds = {};
  /** Only what is about something else now is drawn anew: the rest keeps its pictures and where it was moved to. */
  const fill = (name, box, of, make) => { const key = JSON.stringify(of); if (holds[name] !== key) { holds[name] = key; swap(box, make()); } };
  const draw = async () => {
    const mark = ++asked, now = await get('today');
    if (now.taken && !now.plan.length) now.check = (await get('home').catch(() => null))?.tools.find(x => x.id === 'library-check')?.next;   // it may not run every day
    if (mine !== turn || mark < drawn) return;   // an answer from before the last decision
    drawn = mark;
    if (waits && now.taken) { show(); return; }   // it is a page of its own as long as nothing was read
    for (const p of now.plan) if (!p.done && homeStep.adds[p.name]?.some(n => followed.has(n))) p.busy = 'want';
    data = now;
    age();
    const same = JSON.stringify({ ...data, clock: 0, ...(data.taken && { far: 0 }) });
    if (same === before) return;
    if (before) { counted = 0; count(); }
    before = same;
    bring.bin = data.bin;
    paint();
  };
  const age = () => {
    const minutes = Math.max(0, Math.round((Date.now() / 1000 - data.taken) / 60)), says = new Intl.RelativeTimeFormat(place(), { numeric: minutes ? 'always' : 'auto' }).format(...(!minutes ? [0, 'second'] : minutes < 90 ? [-minutes, 'minute'] : minutes < 2880 ? [-Math.round(minutes / 60), 'hour'] : [-Math.round(minutes / 1440), 'day']));
    page.querySelectorAll('.read-at time').forEach(e => { e.textContent = says; });
  };
  const look = async () => { await post('look'); await draw(); };
  const paint = () => {
    if (!readable(data)) { put(mine, shownSections().every(s => s === 'other' && data.servers.includes('plex')) ? homeQuiet(data) : homeBegin(data)); return; }   // there is nothing a library could be read from
    if (!data.taken) { waits = true; put(mine, homeFirst(data, look)); return; }
    const at = boxes.shelf.querySelector('.shelf')?.scrollLeft, step = homeStep.name, acted = boxes.hero.querySelector('.say')?.contains(document.activeElement), today = new Date().toDateString();
    fill('day', boxes.day, [data.night, data.troubles, data.reading, today], () => homeDay(data, look));
    fill('lines', boxes.lines, [data.silent, data.said, data.notes, data.dangers], () => homeLines(data));
    swap(boxes.hero, homeHero(data, { draw, paint, choose }));
    fill('lanes', boxes.lanes, [data.lanes, data.unheard, data.fix_of, data.music], () => homeLanes(data));
    fill('rooms', boxes.rooms, [data.night, data.kinds, data.other, data.disk, data.limit, data.copies, data.copies_of], () => h('div', { class: 'two sleeps sec' }, homeNight(data.night), homeSpace(data)));
    fill('shelf', boxes.shelf, [data.recent, today], () => homeShelf(data.recent));
    fill('last', last, data.reading, () => homeRead(data, look));
    if (!boxes.day.isConnected) put(mine, boxes.day, boxes.lines, boxes.hero, h('div', { class: 'wrap' }, boxes.lanes, boxes.rooms, boxes.shelf, last));
    if (at) boxes.shelf.querySelector('.shelf')?.scrollTo({ left: at, behavior: 'instant' });
    if (acted && homeStep.name !== step) boxes.hero.querySelector('.say h1').focus({ preventScroll: true });   // the same button would be about another film now
    age();
  };
  const choose = (name, kept = true) => {
    Object.assign(homeStep, { name, kept });
    paint();
    const line = page.querySelector('.kick');   // on a phone the steps stand below the one that is shown
    if (line?.getBoundingClientRect().top < 0) page.querySelector('.hero').scrollIntoView();
  };
  await draw();
  renewing(mine, draw);
  let ticks = 0;
  every(2, mine, async () => { if (data.reading || waits || ++ticks % 10 === 0) await draw(); });   // while the library is read it is asked more often
}

/** The line at the top: how the last night went, and from when the library is. */
function homeDay(data, look) {
  const ill = data.troubles.map(x => x.id), ran = data.night.filter(j => j.last && TONE[j.last.state] !== 'live'), bad = ran.filter(j => !j.last.good && ill.includes(j.id)), good = ran.filter(j => j.last.good).length;
  const fell = [...bad.map(j => ({ ...j, ...j.last, end: clockOf((minutesOf(j.last.start) + (j.last.seconds || 0) / 60) % 1440) })), ...data.troubles.filter(x => !bad.some(j => j.id === x.id))], most = 2;
  return h('div', { class: 'day' }, h('b', { class: 'date' }, new Date().toLocaleDateString(place(), { weekday: 'long', day: 'numeric', month: 'long' })),
    good > 0 && h('span', { class: 'ran' }, sign('ok'), h('span', {}, good < ran.length ? woven(many('home_night', ran.length), { good: h('b', {}, number(good)) }) : many('home_well', good))),
    fell.slice(0, most).map(x => h('span', { class: 'ran' }, sign(HOME_HOW[TONE[x.state]] || 'ask'), h('span', {}, x.end && HOME_ENDS[x.state] ? phrase(HOME_ENDS[x.state], { name: h('b', {}, bdi(x.name)), time: latin(x.end) }) : phrase('head_trouble', { name: h('b', {}, bdi(x.name)), state: of('states', x.state) }),
      ' ', h('a', { class: 'link', href: x.deed ? `#/log/deeds/${x.deed}` : '#/tool/' + x.id }, t('log_reason'))))),
    fell.length > most && h('a', { class: 'link', href: '#/tools' }, many('home_others', fell.length - most)),
    h('span', { class: 'read-at' }, homeRead(data, look)));
}
/** From when the library is, with the way to a new one. */
const homeRead = (data, look) => data.reading ? [h('span', {}, t('home_reading')), h('button', { type: 'button', class: 'sq', 'aria-disabled': 'true', 'aria-label': t('home_reading') }, sign('runs', 'small'))] : [h('span', {}, phrase('home_read', { when: h('time') })), h('button', { type: 'button', class: 'sq', title: t('home_read_now'), 'aria-label': t('home_read_now'), onclick: doing(look) }, icon('again'))];
const HOME_ENDS = { failed: 'home_failed', unfinished: 'home_unfinished', lost: 'home_lost' };
const HOME_HOW = { live: 'runs', good: 'ok', bad: 'no', warn: 'ask', soft: 'odd' };

/** What else has to be said before anything else: a file that may do harm, a server that is silent, a file of the desk that cannot be read. */
function homeLines(data) {
  const lines = [...notice({ ...data, reading: false }).map(l => [...l.lastChild.childNodes]), ...data.notes.map(n => sentence('note_' + n.code, { file: n.file, detail: n.detail }))];
  return lines.length + (data.dangers || 0) > 0 && h('div', { class: 'wrap said-first' }, data.dangers > 0 && h('p', { class: 'notice' }, sign('no'), h('span', {}, h('b', {}, many('threat_home', data.dangers)), gap(), h('a', { class: 'link', href: '#/security' }, t('threat_see')))), lines.map(l => h('p', { class: 'notice' }, sign('ask'), h('span', {}, l))));
}

/** The plan of the day: one step large, and all of them beside it. */
function homeHero(data, { draw, paint, choose }) {
  const plan = data.plan, left = plan.filter(p => !p.done), free = left.filter(p => !p.busy), chosen = plan.find(p => p.name === homeStep.name);
  const one = chosen && (homeStep.kept || free.includes(chosen)) ? chosen : free[0] || left[0], newest = data.recent[0];
  if (one !== chosen) homeStep.kept = false;
  homeStep.name = one ? one.name : '';
  const art = one ? one.about.art : newest?.art;
  if (homeArt.of !== art || homeArt.image?.complete && !homeArt.image.naturalWidth) Object.assign(homeArt, { of: art, image: wide(art) });
  const film = newest && [gap(), sentence('home_last_in', { title: newest.title, when: moment(Date.parse(newest.added) / 1000) })];
  const coming = data.check && [gap(), sentence('home_next_check', { when: next(data.check) })];
  const first = joined(data)[0], tonight = () => first === 'films' ? h('a', { class: 'btn big', href: '#/films/tonight' }, t('pick_tonight')) : h('a', { class: 'btn big', href: sectionPlace(first) }, of('sections', first));
  const rests = Object.values(data.lanes).some(l => l.count) || data.music?.wished > 0, alarm = data.dangers > 0;   // the plan has no step, and below there is still something to decide, or above
  if (!plan.length) return h('section', { class: 'hero alone' }, homeArt.image, h('div', { class: 'say calm' }, h('h1', { tabindex: -1 }, sign(alarm ? 'odd' : 'ok', 'large'), t(alarm ? 'home_nothing_else' : rests ? 'home_nothing' : 'all_well')), h('p', { class: 'why' }, t(rests ? 'home_nothing_text' : 'plan_empty'), film, coming),
    h('div', { class: 'row' }, tonight(), first !== 'music' && button(t('check_now'), async () => { await post('run', { id: 'library-check', action: 'check' }); tell(t('check_begun')); }, { class: 'btn quiet big' }))));
  const more = async () => {
    const had = data.plan.length;
    await post('plan-more');
    homeStep.kept = false;
    const now = (await get('today')).plan.length;
    if (now > had) await draw(); else tell(t('home_no_more'));
  };
  return h('section', { class: 'hero' }, homeArt.image, one ? homeSay(one, plan, { draw, choose, next: free[(free.indexOf(one) + 1) % free.length] }) : h('div', { class: 'say calm' }, h('h1', { tabindex: -1 }, sign('ok', 'large'), t('home_all_done')), h('p', { class: 'why' }, t('home_all_done_text'), film),
    h('div', { class: 'row' }, button(t('home_more'), more, { class: 'btn go big' }), tonight())), homePlan(plan, one, { paint, choose }));
}

/** One step, with what can be done about it. */
function homeSay(one, plan, { draw, choose, next: after }) {
  const p = planned(one), film = p.film, come = p.come, name = `\u2068${p.title}\u2069`, away = (what, key) => ({ take: () => decide(what, key, p.title, draw), back: () => post('decide', { what, key: String(key), title: p.title, back: true }) });
  const finding = { tool: one.tool, group: one.group, id: one.id };
  const leave = one.kind === 'part' ? away('parts', one.part.tmdb) : one.kind === 'poor' || one.done === 'fine' ? away('fine', one.of) : {
    take: async () => { const { before: old } = await post('aside', finding); tell(t('left_out', { title: name }), t('undo'), async () => { await post('back', { ...finding, before: old }); await draw(); }); await draw(); },
    back: () => post('back', finding) };
  const on = async what => { homeStep.kept = false; await what(); };
  const act = one.busy ? h('button', { type: 'button', class: 'btn big', 'aria-busy': 'true', 'aria-disabled': 'true' }, homeBusy(one.busy))
    : come ? button(t('bring_it'), () => on(async () => { if (await bring([{ n: come.n, of: one.of, file: come.file }], p.title, true, beware(come, one.language))) await draw(); }), { class: 'btn go big' })
    : one.kind === 'part' ? button(t('want_it'), () => on(async () => { homeStep.adds[one.name] = await want(one.saga_id, [one.part.tmdb]); await draw(); }), { class: 'btn go big' }) : h('a', { class: 'btn go big', href: p.where }, t('find_copy'));
  const side = (title, [word, kind, text]) => h('div', {}, h('dt', {}, t(title)), h('dd', {}, h('b', {}, word), text && h('small', {}, kind && sign(kind, 'small'), h('span', {}, text))));
  const onward = after && after !== one && button(t('next_step'), async () => choose(after.name, false), { class: one.done ? 'btn big' : 'btn quiet big' });
  return h('div', { class: 'say' }, h('p', { class: 'kick' }, h('b', {}, t('home_step', { n: plan.indexOf(one) + 1, all: plan.length })), h('span', {}, p.sub)), h('h1', { class: p.title.length > 26 && 'long', tabindex: -1 }, bdi(p.title)),
    h('p', { class: 'of' }, [film.year, film.genres?.length > 0 && listed(film.genres.slice(0, 3).map(g => of('genres', g))), film.min && length(film.min * 60), film.rating && t('rated', { rating: number(film.rating) })].filter(Boolean).join(t('comma'))),
    one.done ? [h('p', { class: 'settled' }, sign('ok', 'large'), h('span', {}, of('home_done', one.done))), h('div', { class: 'row' }, onward, ['fine', 'unwanted', 'aside'].includes(one.done) && button(t('undo'), async () => { await leave.back(); word.replaceChildren(); await draw(); }, { class: 'btn quiet big' }))]
      : [h('p', { class: 'why' }, p.why), h('dl', { class: 'swap' }, side('have_now', p.have), icon('arrow'), side(come ? 'home_came' : 'wished', p.wish)), come && h('p', { class: 'release' }, size(come.size), h('span', { class: 'name', dir: 'ltr', title: plainly(come.release) }, plainly(come.release))),
        h('div', { class: 'row' }, act, !one.busy && [come && h('a', { class: 'btn big', href: p.where }, t('find_better')), button(t(one.kind === 'part' ? 'not_wanted' : 'copy_is_fine'), () => on(leave.take), { class: 'btn big' })], onward),
        h('p', { class: 'after' }, come ? bin() : t(one.kind === 'part' ? 'home_after_part' : 'home_after_find'))]);
}

/** Every step of this day with how it stands. What was done before the last four is folded away. */
function homePlan(plan, one, { paint, choose }) {
  const done = plan.filter(p => p.done).length, at = plan.indexOf(one), start = Math.floor((plan.length - 1) / HOME_ROUND) * HOME_ROUND, early = at >= 0 && at < start, open = homeStep.before || early;
  const row = (p, i) => {
    const now = p === one, q = planned(p);
    return h('li', { class: `${p.done ? 'did' : ''} ${open && i < start ? 'past' : ''}`.trim(), 'data-row': p.name }, h('button', { type: 'button', 'aria-current': now && 'step', onclick: () => choose(p.name) }, homeFace(p), h('span', {}, h('b', { class: 'name', dir: 'auto' }, q.title), h('span', { class: 'sub' }, p.done ? of('home_done', p.done) : p.busy ? homeBusy(p.busy) : q.sub)),
      p.done ? sign('ok', '', t('home_step_done')) : p.busy ? sign('runs') : !now && icon('fwd')));
  };
  return h('div', { class: 'plan' }, h('header', {}, h('h2', {}, t('plan_today')), h('span', {}, t('home_plan_done', { done, all: plan.length }))), h('div', { class: 'quarters', 'aria-hidden': 'true' }, plan.map(p => h('i', { class: p.done ? 'did' : p === one ? 'now' : '' }))),
    start > 0 && h('button', { type: 'button', class: 'earlier', 'aria-expanded': String(open), onclick: () => { Object.assign(homeStep, { before: !open }, early && { name: '', kept: false }); paint(); } }, t('home_before', { count: start }), icon(open ? 'fold' : 'unfold')), h('ol', {}, plan.slice(open ? 0 : start).map(row)));
}

/** Where the repairs of all sections are led to from: those of the films, or of the series when only they have any. `of`: how many each has. */
const fixPlace = (of = counts.fix_of || {}) => of.films || 'films' in of && !of.series ? '#/films/fix' : 'series' in of && '#/series/fix';
const HOME_CAUSES = { better: 'ok', packed: 'crate', disc: 'crate', sample: 'no' };
/** The kinds of what waits for a decision. Their posters show what is wrong: how much of a film is there, which part of a
 *  series is not, how poor a copy is, how it stands with what has come. `own`: only for this section, and only what there is;
 *  `covers`: of the albums that are not there. */
function homeLanes(data, own = '', covers = []) {
  const unheard = data.unheard.filter(s => !own || s === SECTIONS[own][2]), lanes = { ...data.lanes, wish: { count: data.music?.wished || 0, faces: covers } };
  const has = s => own ? own === s : joined(data).includes(s);
  const face = (f, says, ...over) => h('span', { class: 'face', title: `\u2068${f.title}\u2069${t('comma')}${says}` }, poster(f.art, f.title), over);
  const over = {
    fix: f => f.kind === 'short' && f.part ? face(f, t('home_part_of', { part: percent(f.part) }), h('span', { class: 'lost', css: { '--v': f.part } })) : f.kind === 'dub_only' ? face(f, t('plan_dub_only'), h('span', { class: 'lab' }, t('home_dub'))) : face(f, t({ short: 'plan_short', gap: 'tab_gap' }[f.kind] || 'tab_wrong'), sign('ask')),
    part: f => f.state === 'missing' ? h('span', { class: 'gap', title: `\u2068${f.title}\u2069${t('comma')}${t('part_missing')}` }, f.n) : h('span', { class: 'face', title: f.title }, poster(f.art, f.title)),
    poor: f => face(f, f.sharp, h('span', { class: 'lab', dir: 'ltr' }, f.sharp)), wish: f => h('span', { class: 'face', title: f.title }, poster(f.art, f.title)),
    stuck: f => face(f, of('stuck', f.cause), HOME_CAUSES[f.cause] === 'crate' ? h('span', { class: 'mk pack', 'aria-hidden': 'true' }, icon('crate')) : sign(HOME_CAUSES[f.cause] || 'ask')) };
  const { dub_only: dubs, short: shorts, gap: gaps } = lanes.fix.kinds, others = lanes.fix.count - gaps, both = !own && data.fix_of?.films > 0 && data.fix_of.series > 0;   // the way leads to the films first, and this says where the rest is
  const says = { fix: both ? ['films', 'series'].map(s => of('sections', s) + colon() + number(data.fix_of[s])).join(t('comma')) : gaps ? t(others ? 'lane_gap_text' : 'home_gaps', { count: number(gaps), gaps: number(gaps), others: number(others) }) : dubs && shorts ? t('lane_fix_text', { dubs: number(dubs), shorts: number(shorts) }) : dubs ? t('home_dubs', { count: number(dubs) }) : shorts ? t('home_shorts', { count: number(shorts) }) : t('home_wrong'), part: t('lane_part_text'), poor: t('lane_poor_text'), wish: t('lane_wish_text'), stuck: lanes.stuck.better ? many('home_better', lanes.stuck.better) : t('lane_stuck_text') };
  const untold = key => key === 'stuck' && !lanes[key].count && unheard.length > 0;   // no number at all is not the same as none
  const lane = (key, where) => h('a', { class: 'lane' + (lanes[key].count ? '' : ' none'), href: where, 'data-row': key }, h('span', { class: 'fig' }, h('span', {}, untold(key) ? '\u2013' : number(lanes[key].count)), icon('arrow')), h('h2', {}, t('lane_' + key)), h('p', {}, lanes[key].count ? says[key] : untold(key) ? t('queue_unheard', { names: listed(unheard.map(titled)) }) : t('home_none_' + key)),
    lanes[key].count > 0 && h('span', { class: 'fan', 'aria-hidden': 'true' }, lanes[key].faces.map(over[key])));
  const ways = [(has('films') || has('series')) && ['fix', own ? sectionPlace(own, 'fix') : fixPlace(data.fix_of)], has('films') && ['part', '#/films/sagas'], has('films') && ['poor', '#/films/fix/poor'], has('music') && data.music && ['wish', '#/music/missing'], ['stuck', own ? sectionPlace(own, 'down') : '#/down']]
    .filter(way => way && (!own || lanes[way[0]].count || untold(way[0])));
  return ways.length > 0 && h('nav', { class: 'lanes' + (ways.some(([key]) => lanes[key].count > 999) ? ' long' : ''), 'aria-label': t('home_lanes'), css: { '--n': Math.max(2, ways.length) } }, ways.map(way => lane(...way)));
}

/** What runs while everybody sleeps, on a line of hours that is as long as it has to be. Its day begins at noon, so that a
 *  night is one piece. */
function homeNight(jobs) {
  const head = more => h('header', {}, h('h2', {}, t('at_night')), more);
  if (!jobs.length) return h('section', {}, head(), h('p', { class: 'dim' }, t('night_none'), gap(), h('a', { class: 'link', href: '#/tools' }, t('tools'))));
  const rows = jobs.map(j => ({ ...j, at: (minutesOf(j.last ? j.last.start : j.time) + 720) % 1440, took: (j.last?.seconds || 0) / 60, long: (j.usual || 0) / 60 })), full = r => r.last?.good ? r.took : Math.max(r.took, r.long);
  const from = Math.floor(Math.min(...rows.map(r => r.at)) / 60) * 60, hours = Math.max(2, Math.ceil((Math.max(...rows.map(r => r.at + full(r))) - from) / 60)), each = [1, 2, 3, 4, 6].find(n => hours / n <= 5) || 12, parts = Math.ceil(hours / each), span = parts * each * 60;
  const bar = (kind, start, wide) => wide > 0 && h('i', { class: kind, css: { '--from': (start - from) / span * 100, '--v': wide / span * 100 } });
  const line = r => {
    const tone = r.last ? TONE[r.last.state] : '', live = tone === 'live', well = r.last?.good, rest = Math.max(0, r.long - r.took), cut = !well && !live && r.last && rest > 0;
    const why = r.last && !well && !live && logReason({ tool: r.id, code: r.last.code, detail: r.last.detail }), help = r.last?.deed ? `#/log/deeds/${r.last.deed}` : '#/tool/' + r.id;
    return h('li', { class: 'job', 'data-row': r.id }, h('div', { class: 'who' }, h('a', { class: 'name', dir: 'auto', title: r.name, href: '#/tool/' + r.id }, r.name), h('span', { class: 'sub name', title: (r.last?.facts || []).map(f => `${f.label} ${f.value}`).join(t('comma')) }, [latin(r.time), ...(r.last?.facts || []).map(f => bdi(`${f.label} ${f.value}`))].flatMap((x, i) => i ? [t('comma'), x] : [x]))),
      h('div', { class: 'track', 'aria-hidden': 'true' }, r.last ? [bar((live ? 'live' : tone === 'bad' ? 'ill' : tone === 'warn' ? 'odd' : '') + (cut || live && rest ? ' stops' : ''), r.at, Math.max(r.took, live ? 1 : 0)), (cut || live) && bar(`left ${{ bad: 'ill', warn: 'late' }[tone] || ''} ${r.took || live ? '' : 'alone'}`.trim(), r.at + r.took, rest)] : bar('left alone', r.at, r.long || 1)),
      h('div', { class: 'how' }, sign(r.last ? HOME_HOW[tone || 'soft'] : 'off'), h('div', {}, h('span', {}, r.last ? of('states', r.last.state) : t(r.due ? 'home_not_run' : 'home_not_due')), h('span', { class: 'sub' }, r.last?.seconds ? length(r.last.seconds) : r.usual ? t('home_usually', { time: length(r.usual) }) : ''))),
      why && h('p', { class: 'cause' }, why, gap(), cut && r.took > 0 && [t('home_usual', { time: length(r.usual) }), gap()], h('a', { class: 'link', href: help }, t('log_do'))));
  };
  return h('section', {}, head(h('a', { class: 'link sm end', href: '#/tools' }, t('home_times'))), h('div', { class: 'night', css: { '--n': parts } }, h('div', { class: 'hours', 'aria-hidden': 'true' }, h('div', {}, Array.from({ length: parts + 1 }, (_, i) => h('span', { css: { '--from': 100 * i / parts } }, clockOf((from + i * each * 60 + 720) % 1440))))), h('ol', {}, rows.map(line))));
}

const KINDS = [['4K', 'q4'], ['1080p', 'q1'], ['less', 'qs'], ['series', 'qt'], ['music', 'qm']];
const kindMany = (k, count) => many({ series: 'series', music: 'artists' }[k] || 'films', count);
/** What the disk is full of, what is left, and where it becomes too full. */
function homeSpace(data) {
  const disk = data.disk, rows = [...KINDS.filter(([k]) => data.kinds[k]).map(([k, c]) => [k, c, data.kinds[k][1], kindMany(k, data.kinds[k][0])]), ...(disk ? [['other', 'qo', data.other, ''], ['free', 'qf', disk.free, '']] : [])].filter(([k, , n]) => n > 0 || k === 'free');
  const all = rows.reduce((sum, r) => sum + r[2], 0), keep = disk && disk.total * (1 - data.limit / 100), left = disk && disk.free - keep;
  const until = disk && { size: measured(Math.abs(left)).join(' '), limit: percent(data.limit) };
  if (disk) rows.at(-1)[3] = h('span', { title: t(left < 0 ? 'disk_over' : 'disk_until', until) }, sentence(left < 0 ? 'home_over' : 'home_until', until));
  return all > 0 && h('section', {}, h('header', {}, h('h2', {}, t('space_where')), h('a', { class: 'link sm end', href: '#/space' }, t('details'))),
    h('div', { class: 'share', 'aria-hidden': 'true' }, rows.map(([, c, n]) => h('i', { class: c, css: { '--v': n / all } })), disk && h('span', { css: { '--at': 100 * (1 - keep / all) } })),
    h('ul', { class: 'sums' }, rows.map(([k, c, n, text]) => h('li', { class: k === 'free' && (left < 0 ? 'spare over' : 'spare') }, h('i', { class: c, 'aria-hidden': 'true' }), h('span', {}, t('kind_' + k)), h('span', { class: 'sub' }, text), sized(n)))), homeTwice(data));
}
/** One quiet line: what there is more than one copy of, and what would be free without what is superfluous. The number is of
 *  both sections together, so each has its own with the way to it. */
function homeTwice({ copies, copies_of: of_ }) {
  const names = copies ? ['films', 'series'].filter(s => of_[s] > 0) : [];
  return names.length > 0 && h('p', { class: 'sm dim home-twice' }, copies.size > 0 ? sentence('twice_home_frees', { count: number(copies.open), size: measured(copies.size).join(' ') }) : sentence('twice_home', { count: number(copies.open) }), gap(), strung(names.map(s => h('a', { class: 'link', href: sectionPlace(s, 'copies') }, names.length > 1 ? [of('sections', s), ' ', h('span', { class: 'n' }, number(of_[s]))] : t('show_them')))));
}

const homeShelf = (films, links = [h('a', { class: 'link sm end', href: '#/films/tonight' }, t('pick_tonight'))]) => shelfOf(t('arrived_last'), films, links, f => [h('span', { class: 'sub' }, h('b', { class: ['4K', '1080p'].includes(f.sharp) ? '' : 'warn' }, latin(f.sharp)), t('comma'), size(f.size)), h('span', { class: 'when' }, moment(Date.parse(f.added) / 1000))]);
/** A picture whose title stands beside it or below it, so that nobody hears it twice. */
function silentPoster(f) { const face = poster(f.art, f.title); if (face.alt) face.alt = ''; return face; }
/** A row of posters that is longer than the page. `under`: what stands below the title of one. */
function shelfOf(title, rows, links, under, more = '') {
  if (!rows.length) return '';
  const list = h('ul', { class: `shelf ${more}`.trim(), tabindex: 0, 'aria-label': title }, rows.map(f => h('li', { class: 'film' }, toTitle(f.art, { class: 'whole-link' }, silentPoster(f), h('b', { dir: 'auto', title: f.title }, f.title), under(f)))));
  const by = (way, name) => h('button', { type: 'button', class: 'sq ' + name, title: t('home_' + name), 'aria-label': t('home_' + name), onclick: () => list.scrollBy({ left: way * (document.documentElement.dir === 'rtl' ? -1 : 1) * list.clientWidth * .7 }) }, icon('fwd'));
  const newer = by(-1, 'newer'), older = by(1, 'older'), turns = h('span', { class: 'turns-by' }, newer, older);
  const ends = () => { const at = Math.abs(list.scrollLeft), most = list.scrollWidth - list.clientWidth; turns.hidden = most < 2; newer.ariaDisabled = at < 2 ? 'true' : null; older.ariaDisabled = at > most - 2 ? 'true' : null; };
  list.addEventListener('scroll', ends, { passive: true });
  new ResizeObserver(ends).observe(list);
  return h('section', { class: 'sec home-shelf' }, h('header', {}, h('h2', {}, title), h('span', { class: 'links end' }, links), turns), list);
}

// what stands there before there is a library: nothing is connected, or it is read for the first time

/** The programs that the shown sections are read from. */
const readers = () => shownSections().filter(s => s !== 'other').map(s => SECTIONS[s][2]), readable = data => readers().some(s => data.servers.includes(s));
/** The sections that have a program to read: of the others nothing can be said, not even that all is well there. */
const joined = data => shownSections().filter(s => data.servers.includes(SECTIONS[s][2]));
/** What has to be connected first. With films and series the words are the ones for them, and otherwise they name the programs. */
function firstStep(needs = readers()) {
  const names = listed((needs.length ? needs : ['plex']).map(titled));
  return needs.join() === 'radarr,sonarr' ? [t('first_step'), t('first_step_text')] : [t('first_step_of', { names }), t('first_step_of_text', { names })];
}
/** Home where there is no library to tell of: every section is switched off, or only the other videos are shown. */
function homeQuiet(data) {
  const some = shownSections()[0];
  return h('div', { class: 'wrap begin' }, homeLines(data), h('h1', {}, some ? of('sections', some) : t('home_no_section')), h('p', { class: 'why' }, t(some ? 'home_only_videos' : 'home_no_section_text')), h('div', { class: 'row' }, some && h('a', { class: 'btn go', href: sectionPlace(some) }, t('open')), h('a', { class: some ? 'btn quiet' : 'btn go', href: '#/settings' }, t('to_settings'))), offLine(data.hidden),
    data.night.length > 0 && h('div', { class: 'two sleeps sec' }, homeNight(data.night)));
}

function homeBegin(data) {
  const programs = [...readers(), 'plex'].map(id => [id, titled(id)]), lead = programs.find(([id]) => !data.servers.includes(id)) || [], [title, text] = firstStep();
  return h('div', { class: 'wrap begin' }, homeLines(data), h('h1', {}, title), h('p', { class: 'why' }, text), h('ol', {}, programs.map(([id, name]) => h('li', {}, h('span', { class: 'letter', 'aria-hidden': 'true' }, name[0]), h('div', {}, h('b', {}, latin(name)), h('span', { class: 'sub' }, of('app_about', id))),
    data.servers.includes(id) ? h('span', { class: 'sub joined' }, sign('ok'), t('home_joined')) : h('a', { class: 'btn' + (lead[0] === id ? ' go' : ''), href: '#/app/' + id, 'aria-label': `${t('connect_it')}${colon()}${name}` }, t('connect_it'))))), h('p', {}, h('a', { class: 'link', href: '#/apps' }, t('home_all_apps'))), offLine(data.hidden));   // a program that is connected already may belong to a section that is switched off
}

/** The page keeps its shape while the library is read, and says how far that is. */
function homeFirst(data, look) {
  const stages = [['films', 'radarr'], ['series', 'sonarr'], ...(about.sections.music ? [['music', 'lidarr']] : []), ['plex', 'plex']].filter(s => data.servers.includes(s[1])).map(s => s[0]), at = Math.max(0, stages.indexOf(data.far.at)), { done = 0, all = 0 } = data.far, failed = !data.reading && data.said;
  const bone = v => h('span', { class: 'bone', css: { '--v': v } });
  const stage = (s, i) => h('li', { class: i > at && 'later' }, h('span', {}, sign(i < at ? 'ok' : i === at ? 'runs' : 'wait'), h('b', {}, of('home_stage', s)), i === at && all > 0 && h('span', { class: 'sub' }, t('has_parts', { have: number(done), all: number(all) }))), filled(i < at ? 100 : i === at && all ? 100 * done / all : 0, i < at ? 'done' : i === at && !all ? 'open' : ''));
  return [homeLines({ ...data, said: '' }), h('section', { class: 'hero reads' }, h('div', { class: 'say' }, failed ? [h('h1', {}, sign('no', 'large'), t('home_unread')), h('p', { class: 'why' }, bdi(data.said)), h('div', { class: 'row' }, button(t('home_read_again'), look, { class: 'btn go big' }), h('a', { class: 'btn quiet big', href: '#/apps' }, t('apps')))]
    : [h('h1', {}, t('home_reading_first')), h('p', { class: 'why' }, t('first_read')), h('ol', { class: 'stages' }, stages.map(stage))]), h('div', { class: 'plan', 'aria-hidden': 'true' }, bone(38), h('div', { class: 'quarters' }, Array.from({ length: HOME_ROUND }, () => h('i'))), bones(HOME_ROUND))),
    h('div', { class: 'wrap', 'aria-hidden': 'true' }, h('div', { class: 'lanes', css: { '--n': 4 } }, [52, 64, 46, 58].map(v => h('div', { class: 'lane' }, h('span', { class: 'fig' }, bone(28)), bone(v), h('span', { class: 'fan' }, Array.from({ length: 4 }, () => h('span', { class: 'face' }, h('span', { class: 'p bone' }))))))), h('div', { class: 'two sec' }, h('section', {}, bone(34), bones(4)), h('section', {}, bone(40), bones(4))))];
}

// ---- repairs

const TABS = [['all', () => true], ['come', r => r.come], ['dub_only', r => r.kind === 'dub_only'], ['short', r => r.kind === 'short'], ['gap', r => r.kind === 'gap'], ['wrong', r => !['dub_only', 'short', 'gap', 'poor'].includes(r.kind)]];
const rowKey = r => r.kind === 'poor' ? String(r.of) : [r.tool, r.group, r.id].join('.');

/** What stands above it, each line with its sign. That it is being read is no more than a quiet word. */
const noted = data => notice(data).map((line, i) => { if (data.reading && !i) { line.classList.add('still'); if (data.far.all) line.append(h('span', { class: 'faint n' }, t('has_parts', { have: number(data.far.done), all: number(data.far.all) }))); } return line; });
/** What stands on a page of the library before it was read: the way to begin, or the shape of what is coming. What went wrong
 *  with the reading is said above it. */
const unread = data => !readable(data) ? h('div', { class: 'opening' }, h('h2', {}, firstStep()[0]), h('p', {}, firstStep()[1]), h('div', { class: 'row' }, h('a', { class: 'btn go', href: '#/apps' }, t('fix_connect')))) : data.said && !data.reading ? '' : bones(6);

async function fixPage(mine, section, tab = 'all', key = '', does = '') {
  const place = (...rest) => sectionPlace(section, 'fix', ...rest.filter(Boolean).map(encodeURIComponent)), levels = { look: 'medium', info: 'info' }[tab] || 'high', aside = tab === 'aside', broad = () => innerWidth > 820;   // on a phone the list and the row are two pages
  const asks = () => get('repair', { section, levels, aside: aside ? 1 : 0, poor: tab === 'poor' ? 1 : 0 }), hunt = { words: '', shown: 60 };   // what is searched for, and how many rows are out
  let data = await asks(), rows, before = '', open = ['', ''], checks = false;
  if (mine !== turn) return;
  const filter = (TABS.find(x => x[0] === tab) || TABS[0])[1], top = h('div', { class: 'wrap' }), parts = sectionTabs(section, 'fix'), tabs = h('nav', { class: 'chips kinds', 'aria-label': t('fix') }), list = h('div', { class: aside && 'wrap' }), detail = h('div', { class: 'det' }), clear = h('div', { class: 'wrap' });
  const fitting = () => rows.filter(r => filter(r) && (!hunt.words || (r.title + ' ' + (r.file || '')).toLocaleLowerCase().includes(hunt.words.trim().toLocaleLowerCase())));
  const chosen = () => rows.find(r => rowKey(r) === key), choosing = () => detail.querySelector('.cand > *');   // copies are asked for, or stand there
  const link = (name, text, count) => (count > 0 || name === tab || name === 'all') && h('a', { class: 'chip', href: place(name), 'aria-current': name === tab && 'page' }, text, h('span', { class: 'n' }, number(count)));
  const search = h('input', { type: 'search', class: 'inp', placeholder: t('search'), 'aria-label': t('search'), value: hunt.words, oninput: () => { hunt.words = search.value; hunt.shown = 60; drawList(); } });
  const split = h('div', { class: 'md' }, h('div', { class: 'list' }, h('div', { class: 'find' }, seek(search)), list), detail);
  const check = (given = {}) => button([icon('again'), t('check_now')], async () => {
    if (checks) return;
    checks = true;
    try { await post('run', { id: 'library-check', action: 'check' }); tell(t('check_begun')); await checked(); } finally { checks = false; if (mine === turn) { drawTop(); drawClear(); } }
  }, { class: 'btn small', 'aria-busy': checks && 'true', ...given });
  const drawTop = () => {
    swap(top, noted(data), sectionHead(section, h('div', { class: 'row' }, data.made && h('span', { class: 'sm dim' }, t('made', { time: moment(data.made) })), check())));
    swap(tabs, levels === 'high' && !aside && tab !== 'poor' ? TABS.map(([name, fits]) => link(name, t('tab_' + name), rows.filter(fits).length)) : link('all', t('tab_all'), data.counts.high), section === 'films' && link('poor', t('tab_poor'), data.counts.poor), link('look', t('tab_look'), data.counts.medium), link('info', t('tab_info'), data.counts.info), link('aside', t('aside'), data.counts.aside));
  };
  /** Without a row there is no list and no film beside it, only the good news. */
  const drawClear = () => {
    const none = !aside && !rows.some(filter) && !choosing();
    split.hidden = none; clear.hidden = !none;
    swap(clear, none && (!data.taken ? unread(data) : !data.made ? h('div', { class: 'opening' }, h('h2', {}, t('no_result')), h('p', {}, t('fix_first')), h('div', { class: 'row' }, check({ class: 'btn go' })))
      : calm(t(tab === 'all' ? 'fix_well' : 'fix_none'), t('fix_well_text', { time: moment(data.made) }), tab !== 'all' ? data.counts.high > 0 && h('a', { class: 'btn', href: place() }, t('open_count', { count: number(data.counts.high) })) : section === 'films' && h('a', { class: 'btn', href: '#/films/tonight' }, icon('moon'), t('pick_tonight')))));
  };
  const drawList = () => {
    if (aside) { swap(list, asideList(data.aside, read)); return; }
    const found = fitting();
    if (!key && broad() && found.length) key = rowKey(found[0]);
    const shown = Math.max(hunt.shown, found.findIndex(r => rowKey(r) === key) + 1);
    swap(list, found.length ? [found.slice(0, shown).map(r => h('a', { href: place(tab, rowKey(r)), 'aria-current': rowKey(r) === key && 'true', 'data-row': rowKey(r) }, poster(r.art, r.art ? '' : r.title), h('span', {}, h('b', { dir: 'auto' }, r.title), h('span', { class: 'sm dim' }, brief(r)), r.come && h('span', { class: 'sm comes' }, r.come.here ? sign('ok', 'small') : icon('down'), h('span', {}, t(r.come.here ? 'come_here' : 'come_on_way')))))),
      found.length > shown && button(many('down_more', Math.min(100, found.length - shown)), async () => { hunt.shown = shown + 100; drawList(); }, { class: 'btn small more' })] : h('p', { class: 'dim empty' }, t(hunt.words ? 'clean' : 'nothing_here')));
  };
  const drawDetail = () => {
    const r = chosen(), now = [key, JSON.stringify(r) || ''];
    split.classList.toggle('open', !!location.hash.split('/')[4] && (!!r || !!choosing()));
    if (now[0] === open[0] && !does && (now[1] === open[1] || choosing())) return;   // where somebody chooses a copy, nothing moves
    swap(detail, r ? oneFix(r, gone, () => place(tab), does) : '');
    if (now[0] !== open[0]) detail.scrollTop = 0;
    if (does) history.replaceState(null, '', place(tab, key));   // the search is made once, and not again with the page
    open = now; does = '';
  };
  /** The row that was open is not there any more. The one that took its place is opened, or on a phone the list, there. */
  const leave = at => {
    const left = fitting(), next = left[Math.min(Math.max(at, 0), left.length - 1)];
    key = broad() && next ? rowKey(next) : '';
    history.replaceState(null, '', place(tab, key));
    return () => { if (!key && next) [...list.children].find(x => x.dataset.row === rowKey(next))?.scrollIntoView({ block: 'center' }); };
  };
  const draw = () => { drawTop(); drawList(); if (!aside) drawDetail(); drawClear(); };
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
  put(mine, top, parts, tabs, aside ? list : split, clear);
  draw();
  inView(parts);
  inView(tabs);
  renewing(mine, read);
  if (tab !== 'info' || !data.taken) every(data.taken ? 60 : 5, mine, async () => { if (tab !== 'info' || !data.taken) await read(); });   // that one is long, and nobody waits for it
  if (aside) return;
  list.querySelector('[aria-current]')?.scrollIntoView({ block: 'center' });
  /** Another row of the same list: the page stays, with what is searched for and the place in the list. */
  fixPage.goes = (where, name, to = 'all', row = '', act = '') => {
    if (mine !== turn || where !== SECTIONS[section][0] || name !== 'fix' || to !== tab || act || !row && broad()) return false;
    const last = key;
    key = decodeURIComponent(row);
    drawList(); drawDetail(); drawClear();
    count();
    if (broad()) return true;
    page.focus({ preventScroll: true });
    if (key) window.scrollTo(0, 0); else [...list.children].find(x => x.dataset.row === last)?.scrollIntoView({ block: 'center' });
    return true;
  };
}
fixPage.goes = () => false;

function brief(r) {
  if (r.kind === 'poor') return `${r.about.sharp}${t('comma')}${t('rated', { rating: number(r.about.rating) })}`;
  if (r.kind === 'dub_only' && r.spoken.length) return t('brief_dub', { spoken: listed(r.spoken.map(tongue)), language: tongue(r.language) });
  if (r.kind === 'short' && r.length && r.about && r.server === 'radarr') return t('brief_short', { has: r.length, whole: r.about.min });
  return [r.server === 'sonarr' && r.where ? [bdi(r.where), t('comma')] : '', r.notes[0]?.name, r.notes[0]?.text ? colon() + r.notes[0].text : ''];
}

/** One finding: the film, what is wrong with its file, and what can be done about it. */
function oneFix(r, gone, back, does) {
  const film = r.server === 'radarr' && r.about, poor = r.kind === 'poor', come = r.come, here = come?.here, found = h('div', { class: 'cand' }), table = h('div');
  const search = async () => {
    table.hidden = true;
    found.replaceChildren(h('h3', {}, t('copies')), h('p', { class: 'sm dim asked' }, sign('runs', 'small'), h('span', {}, t('copies_wait'))), bones(4));
    let rows, word;
    try { ({ rows, search: word } = await post('candidates', { server: r.server, of: r.of, file: r.id || '' })); }
    catch (error) { found.replaceChildren(); table.hidden = false; throw error; }
    const best = rows.findIndex(x => x.fits);
    if (best >= 0) find.classList.remove('go');   // now the copy leads
    found.replaceChildren(h('h3', {}, t('copies')), h('p', { class: 'sm dim' }, rows.length ? t('copies_text') : t('copies_none')), h('ul', {}, rows.map((x, i) => h('li', {}, h('span', { class: 'rq' }, latin(x.sharp)), h('div', {}, h('span', {}, latin(x.quality), x.languages.length ? [t('comma'), x.languages.map(tongue).join(t('list_comma'))] : ''), i === best && h('span', { class: 'sm has' }, sign('ok', 'small'), t('best_fit')), !x.right && h('span', { class: 'sm has' }, sign('ask', 'small'), t('other_language')),
      h('div', { class: 'xs faint name', dir: 'ltr', title: plainly(x.release) }, plainly(x.release))), sized(x.size), h('span', { class: 'sm dim n' }, x.peers === null ? '' : many('peers', x.peers)), button(t('grab'), async () => {
        if (!await ask([h('span', { class: 'name sm dim', dir: 'ltr' }, plainly(x.release)), foreign(x, r.language), gap(), t('grab_ask', { title: `\u2068${r.title}\u2069`, server: titled(r.server) }), r.server === 'radarr' ? gap() + bin() : ''], t('grab'))) return;
        await post('grab', { search: word, n: x.n, confirm: true }); tell(t('grab_begun'));
      }, { class: i === best ? 'btn small go' : 'btn small' })))));
  };
  if (film) {
    /** What is, the copy that has come, and what it should be; the sign says which of them is meant. */
    const cell = (value, kind, more) => h('td', { class: more }, h('span', {}, kind && sign(kind, 'small'), h('span', {}, value))), minutes = n => n ? many('minutes', n) : h('span', { class: 'faint' }, t('unknown'));
    const heard = list => list.length ? capital(list.map(tongue).join(t('list_comma'))) : h('span', { class: 'faint' }, t('unknown'));
    const lines = [['row_sharp', latin(film.sharp || t('unknown')), poor, come && latin(come.sharp), come?.better, poor || film.sharp !== '4K' ? t('best_copy') : latin(film.sharp)],
      ['row_sound', heard(r.spoken || []), r.kind === 'dub_only', come && heard(come.languages), come?.languages.includes(r.language), capital(tongue(r.language))],
      ['row_length', minutes(r.length), r.kind === 'short', come && minutes(0), false, minutes(film.min)], ['row_size', film.size ? size(film.size) : t('unknown'), false, come && size(come.size), false, h('span', { class: 'faint' }, t('by_copy'))]];
    table.replaceChildren(h('table', { class: 'pair' }, h('thead', {}, h('tr', {}, h('th'), h('th', {}, t('have_now')), come && h('th', { class: 'new' }, t(here ? 'fix_arrived' : 'fix_coming')), h('th', {}, t('wished')))),
      h('tbody', {}, lines.map(([name, has, odd, comes, good, wish]) => h('tr', {}, h('th', {}, t(name)), cell(has, odd && 'ask', odd ? 'odd' : ''), come && cell(comes, good && 'ok', 'new'), cell(wish))))));
  }
  const undoes = async days => {
    if (poor) { await post('decide', { what: 'fine', key: String(r.of), title: r.title }); tell(t('decided_fine', { title: `\u2068${r.title}\u2069` }), t('undo'), async () => { await post('decide', { what: 'fine', key: String(r.of), title: r.title, back: true }); await renew(); }); return; }
    const { before } = await post('aside', { tool: r.tool, group: r.group, id: r.id, ...(days && { days }) });
    tell(t('left_out', { title: `\u2068${r.title}\u2069` }), t('undo'), async () => { await post('back', { tool: r.tool, group: r.group, id: r.id, before }); await renew(); });
  };
  const can = r.of && (r.server === 'radarr' || r.group === 'files'), find = can && button([icon('search'), t(here ? 'find_better' : 'find_copy')], search, { class: here ? 'btn' : 'btn go' });
  const away = (href, name) => h('a', { class: 'link sm', href, target: '_blank', rel: 'noopener noreferrer', title: t('opens_new') }, name ? t('open_in', { name }) : t('open'));
  if (does === 'search' && find) queueMicrotask(() => find.click());
  return [wide(r.art), h('div', { class: 'in' }, h('a', { class: 'btn quiet small up', href: back() }, icon('back'), t('back_list')), h('div', { class: 'top' }, toTitle(r.art, { 'aria-hidden': 'true', tabindex: -1 }, poster(r.art, r.title)), h('div', {}, h('h2', {}, toTitle(r.art, { class: 'plain-link' }, latin(r.title))), !film && r.where && h('p', { class: 'dim' }, bdi(r.where)),
    film && h('p', { class: 'dim' }, [film.year, genres(film.genres), film.rating && t('rated', { rating: number(film.rating) })].filter(Boolean).flatMap((x, i) => i ? [t('comma'), x] : [x])))),
    h('ul', { class: 'causes' }, poor ? h('li', {}, sign('ask'), h('p', {}, t('why_loved'))) : r.notes.map(n => h('li', {}, sign('ask'), h('p', {}, h('b', {}, n.name), n.text ? [colon(), n.text] : ''))),
      come && h('li', {}, here ? sign('ok') : icon('down'), h('div', {}, h('p', {}, h('b', {}, t(here ? 'come_here_long' : 'come_on_way_long')), !here && come.part > 0 ? [' ', bdi(percent(come.part))] : ''), !here && filled(come.part), h('p', { class: 'xs faint name', dir: 'ltr', title: plainly(come.release) }, plainly(come.release))))),
    h('div', { class: 'row' }, here && button(t('bring_it'), async () => { await bring([{ n: come.n, of: r.of, file: come.file }], r.title, true, beware(come, r.language)); }, { class: 'btn go' }), find, button(t('copy_is_fine'), () => gone(r, () => undoes()), { title: t('right_help') }), !poor && button(t('later'), () => gone(r, () => undoes(30)), { title: t('later_help'), class: 'btn quiet' })),
    here && h('p', { class: 'xs faint binned' }, bin()), table, found,
    (r.file || r.link || r.plex) && h('footer', { class: 'whence' }, r.file && h('span', { class: 'xs faint', dir: 'ltr' }, r.file), titleOf(r.art) && h('a', { class: 'link sm', href: titleOf(r.art) }, t('title_all')), r.link && away(r.link, r.server && titled(r.server)), r.plex && away(r.plex, 'Plex')))];
}

function asideList(rows, again) {
  if (!rows.length) return h('p', { class: 'dim empty' }, t('aside_none'));
  const back = r => r.what === 'finding' ? post('back', { tool: r.tool, group: r.group, id: r.id }) : post('decide', { what: r.what, key: r.key, title: r.title, back: true });
  return h('ul', { class: 'plain' }, rows.map(r => h('li', { 'data-row': [r.what, r.tool, r.group, r.id || r.key].join('.') }, h('div', {}, h('b', { dir: 'auto' }, r.title || t('nameless', { id: r.id || r.key })), r.where && h('span', { class: 'dim' }, ' ', bdi(r.where)), h('div', { class: 'sm dim' }, of('aside_what', r.what), t('comma'), r.until ? t('until', { time: moment(r.until) }) : t('for_good'))), button(t('put_back'), async () => { await back(r); await again(); }, { class: 'btn small' }))));
}

// ---- series of films

async function sagasPage(mine, section, kind = 'one') {
  let data = await get('sagas', { kind }), shown = 24;
  if (mine !== turn) return;
  const top = h('div', { class: 'wrap' }), parts = sectionTabs(section, 'sagas'), tabs = h('nav', { class: 'chips kinds', 'aria-label': t('sagas') }), box = h('div', { class: 'sagas' }), more = h('div', { class: 'row' }), again = async () => { data = await get('sagas', { kind }); if (mine === turn) draw(); };
  /** A part that is not there is a gap in the row, in the place and the size of its poster. */
  const part = p => h('li', { class: p.state === 'missing' ? p.asked ? 'lack asked' : 'lack' : p.state === 'soon' ? 'lack soon' : '' }, p.state !== 'here' ? h('span', { class: 'p hole' }, p.art && poster(p.art), h('span', { dir: 'auto' }, p.title)) : poster(p.art, p.title),
    h('small', {}, p.state === 'missing' && h('b', {}, t(p.asked ? 'part_asked' : 'part_missing')), p.state === 'soon' && h('b', {}, t('part_soon')), h('span', { class: 'n' }, p.year || ''), p.state === 'here' && p.sharp && h('span', { class: ['4K', '1080p'].includes(p.sharp) ? '' : 'warn' }, latin(p.sharp))));
  const saga = s => {
    const gone = s.parts.filter(p => p.state === 'missing'), open = gone.filter(p => !p.asked);
    return h('article', { class: 'saga', 'data-row': s.id }, h('header', {}, h('div', {}, h('h3', {}, latin(s.title)), h('p', { class: 'sm dim' }, gone.length ? phrase(gone.length > 2 ? 'lacks_more' : 'lacks', { have: number(s.have), all: number(s.have + s.gone), names: latin(gone.slice(0, 2).map(p => p.title).join(' · ')), count: number(gone.length - 2) }) : many('parts', s.have))),
      open.length > 0 && h('div', { class: 'row' }, button(t('not_wanted'), async () => { for (const p of open) await post('decide', { what: 'parts', key: String(p.tmdb), title: p.title });
        tell(t('decided_parts', { title: `\u2068${open[0].title}\u2069` }), t('undo'), async () => { for (const p of open) await post('decide', { what: 'parts', key: String(p.tmdb), title: p.title, back: true }); await again(); }); await again(); }, { class: 'btn small quiet' }), button(t(open.length > 1 ? 'want_them' : 'want_it_short'), () => want(s.id, open.map(p => p.tmdb)), { class: 'btn small' }))), h('ul', { class: 'parts' }, s.parts.map(part)));
  };
  const draw = () => {
    swap(top, noted(data), sectionHead(section));
    swap(tabs, ['one', 'more', 'complete'].map(k => h('a', { class: 'chip', href: sectionPlace(section, 'sagas', k), 'aria-current': k === kind && 'page' }, t('sagas_' + k), h('span', { class: 'n' }, number(data.counts[k])))));
    box.classList.toggle('none', !data.rows.length);
    swap(box, data.rows.length ? data.rows.slice(0, shown).map(saga) : !data.taken ? unread(data) : kind === 'complete' ? h('p', { class: 'dim empty' }, of('sagas_none', kind)) : calm(of('sagas_none', kind), t('sagas_none_text'), data.counts.complete > 0 && h('a', { class: 'btn', href: sectionPlace(section, 'sagas', 'complete') }, t('sagas_show'))));
    swap(more, data.rows.length > shown && button(many('down_more', Math.min(24, data.rows.length - shown)), async () => { shown += 24; draw(); }, { class: 'btn quiet' }));
  };
  put(mine, top, parts, tabs, h('div', { class: 'wrap' }, h('p', { class: 'sm dim saga-text' }, t('sagas_text')), box, more));
  draw();
  inView(parts);
  renewing(mine, again);
  if (!data.taken) every(5, mine, again);
}

// ---- an evening

const evening = { minutes: '130', mood: 'any', family: '0', from: 0 };
async function tonightPage(mine, section) {
  let data, asks = 0, stood = null;
  const top = h('div', { class: 'wrap' }), parts = sectionTabs(section, 'tonight'), ask = h('p', { class: 'ask' }), picks = h('div', { class: 'picks' }), under = h('div', { class: 'row under' });
  const choose = (name, values) => h('span', { class: 'pickone' }, h('select', { 'aria-label': t('evening_' + name), name, onchange: async e => { evening[name] = e.target.value; evening.from = 0; try { await read(); } catch (error) { if (!(error instanceof Wrong)) throw error; tell(error.message); } } }, values.map(v => h('option', { value: v, selected: v === evening[name] }, of('evening_of_' + name, v)))), icon('unfold'));
  const about = f => [many('minutes', f.min), genres(f.genres), f.rating && t('rated', { rating: number(f.rating) })].filter(Boolean).join(t('comma'));
  const plays = (f, more) => f.plex && h('a', { class: 'btn ' + more, href: f.plex, target: '_blank', rel: 'noopener noreferrer' }, icon('play'), t('play_in_plex'));
  const first = f => h('article', { class: 'pick' }, h('img', { src: picture(f.art, 'fan'), alt: '', onerror: e => { e.target.onerror = null; e.target.src = picture(f.art, 'large'); } }), h('div', {}, h('h2', {}, toTitle(f.art, { class: 'plain-link' }, latin(f.title))), h('p', {}, about(f)), h('p', { class: 'sm' }, t('evening_ends', { sharp: f.sharp, end: ends(f.min) })), plays(f, 'go')));
  const other = f => h('article', { class: 'pick also' }, poster(f.art, f.title), h('div', {}, h('h2', {}, toTitle(f.art, { class: 'plain-link' }, latin(f.title))), h('p', { class: 'sm' }, about(f)), h('p', { class: 'sm' }, latin(f.sharp)), plays(f, 'small')));
  const ends = minutes => { const [hour, minute] = data.clock.split(':').map(Number), at = (hour * 60 + minute + minutes) % 1440; return [Math.floor(at / 60), at % 60].map(n => String(n).padStart(2, '0')).join(':'); };
  const draw = () => {
    const rows = data.rows, at = i => rows[(evening.from + i) % rows.length];
    swap(top, noted(data), sectionHead(section));
    ask.hidden = !data.taken;
    swap(ask, phrase('evening_ask', { minutes: choose('minutes', ['100', '130', '165', '400']), mood: choose('mood', ['any', 'light', 'tense', 'big', 'deep']), family: choose('family', ['0', '1']) }));
    picks.classList.toggle('none', !rows.length);
    picks.replaceChildren(...(rows.length ? [first(at(0)), ...(rows.length > 2 ? [other(at(1)), other(at(2))] : [])] : [data.taken ? h('p', { class: 'dim empty' }, t('evening_none')) : unread(data)]).filter(Boolean));
    swap(under, rows.length > 3 && button([icon('again'), t('evening_others')], async () => { evening.from = (evening.from + 3) % rows.length; draw(); }), rows.length > 0 && h('span', { class: 'dim sm' }, many('fits', data.count)), data.taken && !data.plex && h('span', { class: 'faint sm' }, t(data.servers.includes('plex') ? 'evening_plex_none' : 'evening_plex')));
  };
  const read = async () => {
    const n = ++asks, wish = { ...evening };
    let found;
    try { found = await get('tonight', wish); } catch (error) { if (mine === turn && n === asks && stood) { Object.assign(evening, stood); draw(); } throw error; }
    if (mine !== turn || n !== asks) return;
    data = found; stood = wish;
    // The best forty come first, in another order each evening.
    const day = new Date().toDateString() + evening.mood, luck = r => [...(day + r.id)].reduce((n, c) => (n * 31 + c.charCodeAt(0)) % 99991, 7);
    data.rows = [...data.rows.slice(0, 60).sort((a, b) => luck(a) - luck(b)), ...data.rows.slice(60)];
    draw();
  };
  put(mine, top, parts, h('div', { class: 'wrap' }, ask, picks, under));
  swap(top, sectionHead(section));
  inView(parts);
  await read();
  if (data && !data.taken) every(5, mine, read);
}
/** A sentence with something to press in the place of its values. */

// ---- space

async function spacePage(mine) {
  let before = '';
  const draw = async () => {
    const data = await get('space'), same = JSON.stringify(data);
    if (mine !== turn || same === before) return;
    before = same;
    put(mine, h('div', { class: 'wrap' }, noted(data), drawSpace(data)));
  };
  await draw();
  renewing(mine, draw);
  every(before.startsWith('{"taken":null') ? 5 : 60, mine, draw);
}

function drawSpace(data) {
  if (!data.taken) return [heading(t('space')), unread(data)];
  const disk = data.disk, { kinds } = data, limit = () => bdi(percent(disk.limit)), whole = disk ? disk.total : Math.max(1, Object.values(kinds).reduce((sum, k) => sum + k[1], 0)), over = disk ? disk.used - disk.total * disk.limit / 100 : 0;
  const parts = KINDS.filter(([k]) => kinds[k]).map(([k, tint]) => [tint, t('kind_' + k), kinds[k][1], () => kindMany(k, kinds[k][0])]);
  if (disk) parts.push(['qo', t('kind_other'), disk.other, () => ''], ['qf', t('kind_free'), disk.free, () => sentence(over > 0 ? 'disk_over' : 'disk_until', { size: measured(Math.abs(over)).join(' '), limit: percent(disk.limit) })]);
  const shown = parts.filter(p => p[2] > 0), share = bytes => { const n = 100 * bytes / whole; return n < 1 ? hundredth(1, '', '<') : hundredth(Math.round(n)); };
  const largest = (title, rows, line) => rows.length > 0 && h('section', { class: 'sec', id: title }, h('header', {}, h('h2', {}, t(title))), h('div', { class: 'shelf' }, rows.map(f => label(f.art, f.title, line(f)))));
  const free = [['stuck', data.stuck[0], data.stuck[1], '#/down'], ['heavy', data.heavy[0], data.heavy[1], ''], ['large', data.large[0], data.large[2], '']].filter(x => x[1]);
  const row = (name, text, bytes, where) => h('li', {}, h('div', {}, h('b', {}, name), h('p', { class: 'sm dim' }, text)), sized(bytes), h('a', { class: 'btn small', href: where }, t('show_them')));
  const spare = [...Object.entries(data.twice).map(([s, x]) => row(t('free_copies'), [of('sections', s), t('comma'), many('free_copies', x.count)], x.size, sectionPlace(s, 'copies', 'one'))), data.binned[0] > 0 && row(t('free_bin'), many('free_copies', data.binned[0]), data.binned[1], '#/bin')].filter(Boolean);
  return [heading(t('space'), disk ? [disk.until ? phrase('space_text', { size: size(disk.until), limit: limit() }) : t('space_over', { limit: percent(disk.limit) }), gap(), disk.until && disk.days !== null && disk.days < 400 ? t('space_days', { days: many('days', disk.days) }) : ''] : ''),
    h('div', { class: 'volume' + (over > 0 ? ' over' : ''), 'aria-hidden': 'true' }, disk && h('p', { css: { '--at': disk.limit } }, h('span', { class: 'xs' }, phrase('space_limit', { limit: limit() }))), h('div', {}, shown.map(([tint, , bytes]) => h('i', { class: tint, css: { '--v': bytes / whole * 100 } })), disk && h('b', { css: { '--at': disk.limit } }))),
    h('div', { class: 'two spaces' }, h('section', {}, h('header', {}, h('h2', {}, t('space_where'))), h('table', { class: 'spent' }, h('tbody', {}, shown.map(([tint, name, bytes, note]) => h('tr', { class: tint === 'qf' && over > 0 ? 'full' : '' }, h('th', {}, h('i', { class: tint }), h('span', {}, name, h('small', {}, note()))), h('td', {}, note()), h('td', {}, share(bytes)), h('td', {}, sized(bytes)))))), offLine(data.hidden, true)),
      (free.length > 0 || spare.length > 0) && h('section', {}, h('header', {}, h('h2', {}, t('space_free'))), h('ul', { class: 'free' }, spare, free.map(([k, count, bytes, where]) => h('li', {}, h('div', {}, h('b', {}, t('free_' + k)), h('p', { class: 'sm dim' }, many('free_' + k, count))), sized(bytes), where ? h('a', { class: 'btn small', href: where }, t('show_them')) : button(t('show_them'), async () => document.getElementById('largest_' + k)?.scrollIntoView({ behavior: 'smooth' }), { class: 'btn small' })))))),
    cameIn(data), largest('largest_heavy', data.largest, f => size(f.size)), largest('largest_large', data.series, s => [many('episodes', s.files), t('comma'), size(s.size)])];
}

/** What came in on each of the last days, against what comes in on a usual one. */
function cameIn({ days, disk }) {
  const most = Math.max(...days.map(d => d[1])), unit = most >= TB ? TB : GB, name = of('sizes', unit === TB ? 'TB' : 'GB'), told = bytes => digits(bytes / unit, bytes / unit < 9.95 && unit === TB ? 1 : 0), day = d => new Date(d + 'T12:00').toLocaleDateString(place(), { day: 'numeric', month: 'long' });
  return most > 0 && h('section', { class: 'sec' }, h('header', {}, h('h2', {}, t('space_weeks')), disk?.pace > 0 && h('p', { class: 'sm dim end' }, phrase('space_pace', { size: size(disk.pace) }))),
    h('div', { class: 'daily', css: { '--mean': disk?.pace > 0 ? disk.pace / most * 100 : 0 } }, h('ol', {}, days.map(([d, bytes], i) => h('li', { title: `${day(d)}${colon()}${measured(bytes).join(' ')}`, css: { '--v': bytes / most * 100 }, class: i === days.length - 1 ? 'today' : '' }, h('span', { class: 'n' }, bytes > most / 60 ? told(bytes) : ''), h('i'), h('time', { class: 'n', datetime: d }, h('span', { class: 'vh' }, day(d)), h('span', { 'aria-hidden': 'true' }, Number(d.slice(8)))))))),
    h('p', { class: 'xs faint' }, t('space_unit', { unit: name })));
}
