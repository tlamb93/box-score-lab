import { esc, updatedText } from '../format.js';
import { get, H, staleBanner } from '../ui.js';
import { SPORTS } from '../sports/index.js';
import { card, tileLegend, when } from './board.js';

// Eastern-time calendar date, the date the schedules use.
const etDate = d => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit' }).format(d);
const nice = (iso, o = { weekday: 'long', month: 'short', day: 'numeric' }) => new Date(iso + 'T12:00:00').toLocaleDateString(undefined, o);

// One home for every sport: the most recent results and today's games.
export async function today(ctx, manifest) {
  const { app } = ctx;
  document.title = 'Today · Box Score Lab';
  const now = new Date();
  const td = etDate(now), yd = etDate(new Date(now - 864e5));
  const sports = await Promise.all(manifest.sports.filter(s => SPORTS[s.id]).map(async s => {
    const season = s.seasons[0];
    const idx = await get(`data/${s.id}/${season}/index.json`).catch(() => null);
    return idx && { s, season, idx };
  }));
  const blocks = sports.filter(Boolean).map(({ s, season, idx }) => {
    const all = idx.days ? idx.days.flatMap(d => d.games) : idx.weeks.flatMap(w => w.games.map(g => ({ ...g, _wk: w.week })));
    const on = d => all.filter(g => g.date === d).sort((a, b) => when(a) - when(b));
    const past = [...new Set(all.filter(g => g.date < td && g.status === 'final').map(g => g.date))].sort().at(-1);
    const recent = past && (new Date(td) - new Date(past)) / 864e5 <= 4 ? past : null;
    const tg = on(td);
    const next = tg.length ? null : [...new Set(all.filter(g => g.date > td).map(g => g.date))].sort()[0];
    const boardHref = d => { const g = all.find(x => x.date === d); return idx.days ? H.board(s.id, season, d) : H.board(s.id, season, g?._wk); };
    const grid = (d, label) => {
      const gs = on(d);
      return `<div class="tday"><h3 class="sh"><a href="${boardHref(d)}">${esc(label)}</a><span class="dim"> · ${gs.length} game${gs.length === 1 ? '' : 's'}</span></h3>
        <div class="games">${gs.map(g => card(s.id, g, idx.teams, idx.rankings?.ranks)).join('')}</div></div>`;
    };
    const parts = [], shown = [...(recent ? on(recent) : []), ...tg];
    if (recent) parts.push(grid(recent, recent === yd ? 'Last night' : nice(recent)));
    if (tg.length) parts.push(grid(td, 'Today'));
    if (next) parts.push(`<p class="tnext">Next games: <a href="${boardHref(next)}">${esc(nice(next))} · ${on(next).length} game${on(next).length === 1 ? '' : 's'} ›</a></p>`);
    if (!parts.length) parts.push(`<p class="tnext"><a href="${H.board(s.id, season)}">${esc(SPORTS[s.id].name)} scores ›</a></p>`);
    return { html: `<section class="tsport" id="t-${s.id}"><h2><a href="${H.board(s.id, season)}">${esc(SPORTS[s.id].name)}</a></h2>${parts.join('')}</section>`, idx, key: tileLegend(s.id, shown) };
  });
  const upd = blocks.map(b => b.idx.updated).sort().at(-1);
  app.innerHTML = `
  <section class="hero"><h1>Today</h1><p>${esc(nice(td, { weekday: 'long', month: 'long', day: 'numeric' }))} · ${esc(updatedText(upd))}</p></section>
  ${staleBanner(blocks.map(b => b.idx.updated).sort()[0])}
  ${blocks.find(b => b.key)?.key || ''}
  ${blocks.map(b => b.html).join('')}`;
}
