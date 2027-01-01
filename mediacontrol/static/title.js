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

// All about one film or one series: what it is, what of it wants a look, its files and where each came from, its torrents, and
// what happened with it. Radarr or Sonarr is asked when the page is opened, and Plex and both of them are one press away.

/** Why a server did not answer, in the words for a question: those of an order would speak of what it began. */
const quietly = ({ code, detail }) => { const says = of('log_faults', code); return says === code || code === 'server_said' ? because(code, detail) : says.replace('{name}', detail) + t('full_stop'); };
const HAPPENED = { came: ['ok'], replaced: ['', 'again'], deleted: ['', 'bin'], missing: ['ask'], gone: ['off'] };   // a sign, or a drawing where it is neither good nor bad
const TITLE_LINES = 7, TITLE_EPISODES = 60;   // of the history so many stand there at first, and so many episodes the desk tells at once

/** How bright a picture can be, by the short words of Radarr and Sonarr. */
const brightness = text => String(text || '').split(/\s+/).filter(Boolean).map(x => ({ DV: of('hdr', 'dv'), HDR10PLUS: 'HDR10+', HLG: of('hdr', 'hlg') })[x.toUpperCase()] || x).join(' ');
/** The languages of a file, and how many of its tracks do not tell theirs. */
const fileTongues = (f, most = 9) => [...f.spoken.slice(0, most).map(tongue), ...(f.unnamed > 0 && f.spoken.length < most ? [t('copy_unnamed')] : [])];
/** Whether it has the sound of the original, as a sign for what is not in order and in words for all of it. */
const original = f => f.original === true ? h('span', { class: 'tw-gain' }, sign('ok', 'small'), of('title_original', 'yes')) : f.original === false ? h('span', { class: 'ti-odd' }, sign('ask', 'small'), of('title_original', 'no')) : f.spoken.length + f.unnamed > 0 && h('span', { class: 'dim' }, of('title_original', 'unsure'));
/** That it is shorter or longer than it should be, and how long that is. */
const lengthOdd = f => ['short', 'long'].includes(f.length) ? of('title_length', f.length).replace('{minutes}', many('minutes', Math.round(f.expected))) : '';

/** All there is to say of one file: what is in it, and where it came from. `said`: what stands at the head of the page already. */
function fileFacts(f, server, said = false) {
  const out = [], fact = (name, value, more = '') => { const inside = [value].flat(9).filter(x => x || x === 0); if (inside.length) out.push(h('div', { class: more }, h('dt', {}, name), h('dd', {}, inside))); };
  const { codec, channels, tracks } = f.sound, before = f.source.before, names = [...new Set(f.subtitles)], most = 8;
  fact(t('row_sharp'), strung([f.sharp && h('b', {}, latin(f.sharp)), f.picture && latin(f.picture.replace(/x/i, '\u00d7')), f.hdr && latin(brightness(f.hdr)), f.video && latin(f.video)]));
  fact(of('copy_lines', 'data'), f.data && copyData(f.data, f.whole));
  fact(of('copy_lines', 'language'), fileTongues(f).length > 0 && [h('span', {}, capital(fileTongues(f).join(t('comma')))), original(f)], 'apart');
  fact(t('row_sound'), strung([codec && latin([codec, channels && Number(channels).toFixed(1)].filter(Boolean).join(' ')), tracks > 1 && t('title_tracks', { count: number(tracks) })]));
  fact(t('fact_texts'), names.length > 0 && [capital(names.slice(0, most).map(tongue).join(t('comma'))), names.length > most && [' ', t('and_more', { count: number(names.length - most) })]]);
  fact(t('row_length'), f.minutes && !(said && !lengthOdd(f)) && [h('span', {}, many('minutes', Math.round(f.minutes))), lengthOdd(f) && h('span', { class: 'ti-odd' }, sign('ask', 'small'), lengthOdd(f))], 'apart');
  fact(t('row_kind'), latin(sourceOf(f.quality).name));
  fact(t('row_size'), f.size > 0 && !said && size(f.size));
  fact(t('fact_source'), cameFrom({ ...f.source, when: f.source.when || f.added }, server), 'wide');
  fact(t('title_before'), before && [before.name && h('span', { class: 'rel', dir: 'ltr' }, plainly(before.name)), h('span', { class: 'from' }, origin(before.site && { site: before.site }), h('span', {}, of('source_left', before.why)), before.when > 0 && h('time', { title: moment(before.when) }, daySaid(before.when)))], 'wide');
  fact(of('copy_lines', 'file'), f.path && h('span', { class: 'rel', dir: 'ltr' }, plainly(f.path)), 'wide');
  return h('dl', { class: 'facts ti-facts' }, out);
}

async function titlePage(mine, section, n, season = '', start = '') {
  const server = SECTIONS[section][2], films = section === 'films', label_ = titled(server), wish = { season, start }, unfolded = new Set();
  const up = h('a', { class: 'btn quiet small up show', href: sectionPlace(section, 'all') }, icon('back'), of('section_all', section));
  const top = h('div', { class: 'ti-top' }), said = h('div', { class: 'ti-said' }), main = h('div', { class: 'ti-main' }), side_ = h('div', { class: 'ti-side' });
  let data = null, asks = 0, whole = false, ticks = 0;

  const read = async () => {
    const mark = ++asks, now = await get('title', { server, n, season: wish.season, start: wish.start });
    if (mine !== turn || mark !== asks) return;
    data = now;
    document.title = `${data.title} \u2013 ${t('name')}`;
    draw();
  };
  const knows = part => !data.unread.includes(part);   // whether the server answered this question

  // ---- the head: what it is, and what there is of it

  const figures = () => {
    const f = films && data.files[0], held = films ? null : data.seasons.reduce((all, s) => ({ have: all.have + s.have, episodes: all.episodes + s.episodes, size: all.size + s.size }), { have: 0, episodes: 0, size: 0 }), fig = (name, value) => value && h('div', {}, h('dt', {}, name), h('dd', {}, value));
    const rows = f ? [fig(t('row_sharp'), f.sharp && [latin(f.sharp), f.hdr && h('small', {}, latin(brightness(f.hdr)))]), fig(t('row_sound'), fileTongues(f).length > 0 && [f.original === false && sign('ask', '', of('title_original', 'no')), capital(fileTongues(f, 2).join(t('comma'))), f.spoken.length > 2 && h('small', {}, t('and_more', { count: number(f.spoken.length - 2) }))]),
      fig(t('row_length'), f.minutes && [f.length === 'short' && sign('ask', '', lengthOdd(f)), many('minutes', Math.round(f.minutes))]), fig(t('row_size'), f.size > 0 && sized(f.size, 'free'))]
      : held?.episodes > 0 ? [fig(of('app_facts', 'episodes'), knows('files') ? t('has_parts', { have: number(held.have), all: number(held.episodes) }) : number(held.episodes)), fig(t('title_seasons'), number(data.seasons.filter(s => s.season).length)), fig(t('row_size'), held.size > 0 && sized(held.size, 'free'))] : [];
    return rows.some(Boolean) && h('dl', { class: 'ti-figs' }, rows);
  };
  const drawTop = () => drawnAnew(top, [data.art, data.title, data.year, data.genres, data.min, data.rating, data.cert, data.language, data.wanted, data.files, data.seasons, data.plex, data.link, data.live, data.silent, data.unread], () => [wide(data.art), h('div', { class: 'wrap' }, up,
    (!data.live || data.silent.length > 0) && h('p', { class: 'notice' }, sign('ask', 'small'), h('span', {}, data.live ? [data.silent.map((x, i) => [i > 0 && gap(), quietly(x)]), data.unread.map(part => [gap(), of('title_unread', part)])] : t('title_old', { name: label_ })), button(t('retry'), read, { class: 'btn small' })),
    h('div', { class: 'ti-head' }, poster(data.art, data.title), h('div', {}, h('h1', {}, bdi(data.title)), h('p', { class: 'ti-line' }, [data.year > 0 && String(data.year), genres(data.genres), films && data.min > 0 && many('minutes', data.min), data.rating > 0 && t('rated', { rating: number(data.rating) }), data.cert && latin(data.cert), data.language && sentence('title_language', { language: tongue(data.language) })].filter(Boolean).map(x => h('span', {}, x))),
      figures(), films && !data.files.length && knows('one') && h('p', { class: 'ti-none' }, sign('off'), h('span', {}, h('b', {}, t('title_no_file')), gap(), sentence(data.wanted ? 'title_wanted' : 'title_unwanted', { name: label_ }))),
      h('div', { class: 'row' }, data.plex && h('a', { class: 'btn go', href: data.plex, target: '_blank', rel: 'noopener noreferrer' }, icon('play'), t('play_in_plex')), data.link && h('a', { class: 'btn', href: data.link, target: '_blank', rel: 'noopener noreferrer' }, icon('open'), t('open_in', { name: label_ }))))))]);

  // ---- what wants a look: what may do harm, what the check found, more than one copy, and what is on its way

  const drawSaid = () => drawnAnew(said, [data.threats, data.findings, data.copies, data.downloads, new Date().toDateString()], () => {
    const line = (key, mark, text, href, way) => h('li', { 'data-row': key }, mark, h('div', {}, text), h('a', { class: 'btn small', href }, way)), part = r => ({ high: 'all', medium: 'look' })[r.level] || 'info', most = 4;
    const found = data.findings.slice(0, most).map(r => line(rowKey(r), sign(r.level === 'info' ? 'odd' : 'ask'), r.notes.map(x => h('p', {}, h('b', {}, x.name), x.text && [colon(), x.text], r.where && h('span', { class: 'dim' }, t('comma'), bdi(r.where)))), sectionPlace(section, 'fix', part(r), encodeURIComponent(rowKey(r))), [t('details'), h('span', { class: 'vh' }, colon(), r.notes[0]?.name)]));
    const twice = data.copies, one = twice.length === 1 && twice[0];
    const loads = data.downloads.slice(0, most).map(d => line(d.key, d.state === 'stuck' ? sign('ask') : icon('down'), [h('p', {}, h('b', {}, t(d.state === 'stuck' ? 'lane_stuck' : 'title_downloads')), d.state === 'stuck' ? [colon(), of('stuck', d.cause)] : d.part > 0 && [' ', bdi(percent(d.part))], d.size > 0 && [t('comma'), size(d.size)], ' ', origin(d.source)), d.state !== 'stuck' && filled(d.part, d.state === 'active' ? '' : 'waits'), h('p', { class: 'rel xs faint', dir: 'ltr' }, plainly(d.release))], downPlace(server), t('threat_to_downloads')));
    const more = Math.max(0, data.findings.length - most) + Math.max(0, data.downloads.length - most);
    const lines = [...found, twice.length > 0 && line('twice', one?.verdict === 'doubt' ? sign('ask') : icon('copy'), h('p', {}, h('b', {}, t('twice_title')), colon(), !one ? many('episodes', twice.length) : one.decided ? of('copy_decided', one.decided) : of('twice_list', one.verdict)), one ? sectionPlace(section, 'copies', one.key) : sectionPlace(section, 'copies'), t('title_compare')), ...loads].filter(Boolean);
    return [threatsHere(data.threats), lines.length > 0 && h('ul', { class: 'causes ti-open', 'aria-label': t('title_findings') }, lines), more > 0 && h('p', { class: 'sm dim' }, t('and_more', { count: number(more) }))];
  });

  // ---- its files: the one of a film, or the episodes of a season

  const seasonName = s => s ? t('title_season', { n: number(s) }) : t('title_specials');
  const seasonHead = h('h2', { tabindex: -1 }), place = (s, from) => sectionPlace(section, n, s, ...(from ? [from] : []));
  const episode = (e, before, twice) => {
    const f = e.file, no = h('b', { class: 'n' }, number(e.episode)), name = h('span', { class: 'ti-name', dir: 'auto' }, e.name || t('title_episode', { n: number(e.episode) })), is = unfolded.has(e.n), air = e.aired && Date.parse(e.aired + 'T12:00'), key = twice.get(e.episode);
    if (!f) return h('li', { class: 'none' + (e.wanted && knows('files') && !(air > Date.now()) ? ' lacks' : ''), 'data-row': e.n }, no, name, h('span', {}, knows('files') ? t(air > Date.now() ? 'part_soon' : 'part_missing') : t('unknown'), air > 0 && [t('comma'), daySaid(air / 1000)]));
    const same = before?.file?.file === f.file, odd = f.original === false ? of('title_original', 'no') : f.length === 'short' ? lengthOdd(f) : '';
    return h('li', { 'data-row': e.n, class: is ? 'open' : '' }, h('button', { type: 'button', 'aria-expanded': String(is), onclick: () => { if (!unfolded.delete(e.n)) unfolded.add(e.n); drawMain(); } }, no, name,
      h('span', { class: 'ti-what' }, odd && sign('ask', 'small', odd), h('span', {}, strung([h('b', {}, latin(f.sharp)), fileTongues(f, 2).length > 0 && capital(fileTongues(f, 2).join(t('list_comma')))])), key && h('span', { title: t('twice_title') }, icon('copy'), h('span', { class: 'vh' }, t('twice_title')))),
      same ? h('span', { class: 'ti-same' }, t('title_same_file')) : sized(f.size), h('span', { class: 'ti-from' }, f.source.site && origin(f.source)), icon('unfold')),
      is && h('div', { class: 'ti-case' }, fileFacts(f, server), key && h('a', { class: 'link sm', href: sectionPlace(section, 'copies', key) }, t('title_compare'))));
  };
  const drawMain = () => {
    if (films) {
      main.hidden = !data.files.length;
      drawnAnew(main, [data.files, new Date().toDateString()], () => data.files.length > 0 && [h('h2', {}, t('title_files')), data.files.map(f => fileFacts(f, server, true))]);
      return;
    }
    const now = data.seasons.find(s => s.season === data.season), twice = new Map(data.copies.filter(c => c.season === data.season).map(c => [c.episode, c.key])), last = data.start + data.episodes.length;
    main.hidden = !data.seasons.length;
    drawnAnew(main, [data.seasons, data.episodes, data.start, data.copies, data.unread, [...unfolded], new Date().toDateString()], () => {
      if (!now) return '';
      seasonHead.textContent = seasonName(now.season);
      return [data.seasons.length > 1 && h('nav', { class: 'chips ti-seasons', 'aria-label': t('title_seasons') }, data.seasons.map(s => h('a', { class: 'chip' + (knows('files') && s.have < s.episodes ? ' lacks' : ''), href: place(s.season), 'aria-current': s === now && 'page', 'data-row': 's' + s.season }, seasonName(s.season), h('span', { class: 'n', dir: 'ltr' }, knows('files') && s.have < s.episodes ? `${number(s.have)}/${number(s.episodes)}` : number(s.episodes))))),
        h('header', {}, seasonHead, h('p', { class: 'dim' }, strung([knows('files') ? t('title_have', { have: number(now.have), all: number(now.episodes) }) : many('episodes', now.episodes), now.size > 0 && size(now.size)]))),
        h('ol', { class: 'ti-eps' }, data.episodes.map((e, i) => episode(e, data.episodes[i - 1], twice))),
        data.count > data.episodes.length && h('div', { class: 'tor-foot' }, h('span', { class: 'n' }, t('from_to', { from: number(data.start + 1), to: number(last), all: number(data.count) })), h('span', { class: 'row' }, data.start > 0 && h('a', { class: 'btn small', href: place(now.season, Math.max(0, data.start - TITLE_EPISODES)) }, t('before_these')), last < data.count && h('a', { class: 'btn small', href: place(now.season, last) }, t('after_these'))))];
    });
    main.removeAttribute('aria-busy');
  };

  // ---- beside them: what happened with it, and its torrents

  const event = (e, i) => {
    const [kind, drawing] = HAPPENED[e.what] || ['off'], pieces = e.pieces.length > 3 ? [e.pieces[0], '\u2026', e.pieces.at(-1), `(${number(e.pieces.length)})`].join(' ') : e.pieces.join(' ');
    return h('li', { 'data-row': 'h' + i }, kind ? sign(kind, 'small') : icon(drawing), h('div', {}, h('p', {}, h('b', {}, of('title_did', e.what)), pieces && [' ', latin(pieces)], h('time', { title: moment(e.at) }, daySaid(e.at))), e.name && h('p', { class: 'rel', dir: 'ltr', title: plainly(e.name) }, plainly(e.name)), e.what === 'came' && cameFrom(e.source, server, { when: 0 })));
  };
  const drawSide = () => {
    const rows = data.history, shown = whole ? rows : rows.slice(0, TITLE_LINES), torrents = data.torrents, most = 6;
    drawnAnew(side_, [rows, whole, torrents, data.history_count, data.unread, new Date().toDateString()], () => [knows('history') && h('section', {}, h('h2', {}, t('title_history')), rows.length ? h('ol', { class: 'ti-past' }, shown.map(event)) : h('p', { class: 'sm dim' }, t('title_history_none', { name: label_ })),
      rows.length > shown.length ? button(many('down_more', rows.length - shown.length), async () => { whole = true; drawSide(); }, { class: 'btn small quiet' }) : data.history_count > rows.length && h('p', { class: 'xs faint' }, t('title_history_more', { count: number(data.history_count - rows.length) }))),
    torrents.length > 0 && h('section', {}, h('h2', {}, t('title_torrents')), h('ul', { class: 'ti-torrents' }, torrents.slice(0, most).map(x => h('li', { 'data-row': x.hash }, h('a', { class: 'rel', dir: 'ltr', href: '#/torrents/' + x.id }, plainly(x.name)), h('p', {}, origin(x), h('span', {}, strung([[of('torrent_states', x.state), x.part < 100 && [' ', bdi(percent(x.part))]], t('torrent_ratio', { ratio: digits(Number(x.ratio || 0), 2) }), size(x.size)])))))), torrents.length > most && h('p', { class: 'sm' }, h('a', { class: 'link', href: '#/torrents' }, t('and_more', { count: number(torrents.length - most) }))))]);
  };
  const draw = () => { drawTop(); drawSaid(); drawMain(); drawSide(); };

  try { await read(); } catch (error) {
    if (error.code !== 'gone') throw error;
    put(mine, h('div', { class: 'wrap' }, up, h('div', { class: 'opening' }, h('h2', {}, t('title_gone', { name: label_ })), h('div', { class: 'row' }, h('a', { class: 'btn', href: sectionPlace(section, 'all') }, of('section_all', section))))));
    return;
  }
  put(mine, top, h('div', { class: 'wrap' }, said, h('div', { class: 'ti-two' }, main, side_)));
  if (mine !== turn) return;
  main.querySelector('.ti-seasons [aria-current]')?.scrollIntoView({ block: 'nearest', inline: 'center' });
  renewing(mine, read);
  every(20, mine, async () => { if (data.downloads.some(d => d.state !== 'stuck') || ++ticks % 15 === 0) await read(); });   // a server is asked for it, so only as long as something comes
  /** Another season of the same series: the page stays, and only its episodes change. */
  titlePage.goes = (where, number_, to = '', from = '') => {
    if (mine !== turn || films || where !== SECTIONS[section][0] || number_ !== String(n)) return false;
    Object.assign(wish, { season: to, start: from });
    unfolded.clear();
    main.setAttribute('aria-busy', 'true');
    read().then(() => { if (mine !== turn || !seasonHead.isConnected) return; seasonHead.focus({ preventScroll: true }); if (seasonHead.getBoundingClientRect().top < 0) main.scrollIntoView({ block: 'start' }); },
      error => { main.removeAttribute('aria-busy'); if (!(error instanceof Wrong)) throw error; if (error.code !== 'left') tell(error.message); });
    return true;
  };
}
titlePage.goes = () => false;
