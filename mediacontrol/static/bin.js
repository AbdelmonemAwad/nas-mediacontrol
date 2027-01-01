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

// What was taken out of the library because another copy has all of it. It lies there as it was until somebody puts it back or
// deletes it for good, and the page says of each one which copy stays.

const binBack = async id => { const { size: free } = await post('bin/back', { id }); tell(t('bin_back_done')); return free; };

/** Under the versions side by side: what can go, and of what cannot the reason. */
function copyGoes(c, moved) {
  const goes = c.versions.filter(v => v.mark === 'extra');
  return !c.decided && goes.length > 0 && h('ul', { class: 'tw-goes' }, goes.map(v => {
    const name = [latin(v.picture), t('comma'), size(v.size)];
    if (v.can) return h('li', {}, h('p', {}, h('b', {}, t('bin_cannot')), gap(), name), h('p', { class: 'dim sm' }, sign('off', 'small'), h('span', {}, why(v.can))));
    return h('li', {}, button([icon('bin'), t('bin_move')], async () => {
      const { id } = await post('bin/move', { key: c.key, path: v.path });
      tell(t('bin_moved'), t('undo'), async () => { await binBack(id); await moved(); });
      await moved();
    }, { class: 'btn small' }), h('p', {}, name), h('p', { class: 'dim sm' }, t('bin_move_text')));
  }));
}

async function binPage(mine) {
  const top = h('div', { class: 'wrap' }), list = h('div', { class: 'wrap' });
  let before = '';
  const draw = async () => {
    const data = await get('bin'), same = JSON.stringify(data);
    if (mine !== turn || same === before) return;
    before = same;
    swap(top, h('a', { class: 'btn quiet small up show', href: '#/space' }, icon('back'), t('space')), heading(t('bin'), data.count > 0 ? [phrase('bin_text', { size: h('b', {}, size(data.size)) })] : ''), data.blind && h('p', { class: 'note bad' }, of('errors', 'bin_book')));
    swap(list, data.rows.length ? h('ul', { class: 'bin' }, data.rows.map(binOne)) : !data.blind && h('p', { class: 'has well' }, sign('ok'), t('bin_empty')));
  };
  const binOne = r => {
    const piece = r.section === 'series' ? `S${String(r.season ?? 0).padStart(2, '0')}E${String(r.episode ?? 0).padStart(2, '0')}` : '', live = r.state === 'in', fact = (name, ...value) => h('div', {}, h('dt', {}, t(name)), h('dd', {}, value));
    const away = async () => {
      if (!await ask([phrase('bin_delete_ask', { size: h('b', {}, size(r.size)) }), h('span', { class: 'name sm dim', dir: 'ltr', css: { display: 'block' } }, plainly(r.name))], t('bin_delete'), '', true)) return;
      const { size: free } = await post('bin/delete', { id: r.id, size: r.size, confirm: true });
      tell(sentence('bin_deleted', { size: measured(free).join(' ') }));
      await draw();
    };
    return h('li', { 'data-row': r.id }, toTitle(r.art, { 'aria-hidden': 'true', tabindex: -1 }, silentPoster({ art: r.art, title: r.title })), h('div', {}, h('h2', {}, toTitle(r.art, { class: 'plain-link' }, bdi(r.title)), piece && [' ', latin(piece)]),
      h('dl', { class: 'facts' }, fact('bin_out', latin(r.picture), r.picture && t('comma'), size(r.size), t('comma'), daySaid(r.at)), fact('bin_stays', latin(r.stays.picture), r.stays.picture && t('comma'), size(r.stays.size)),
        fact('bin_from', h('bdi', { class: 'sm wraps', dir: 'ltr' }, plainly(r.from))), fact('bin_lies', h('bdi', { class: 'sm wraps', dir: 'ltr' }, plainly(r.to)), r.more > 0 && h('span', { class: 'sm dim' }, ' ', many('bin_more', r.more)))),
      live ? h('div', { class: 'row' }, button(t('bin_back'), async () => { await binBack(r.id); await draw(); }, { class: 'btn small' }), button(t('bin_delete'), away, { class: 'btn small away' })) : h('p', { class: 'dim sm' }, of('errors', 'bin_away'))));
  };
  await draw();
  put(mine, top, list);
  renewing(mine, draw);
}
